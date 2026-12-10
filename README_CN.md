# Codex 对抗式代码与吞吐量审计框架（面向 Claude Opus 与 AI 编码智能体）

**[English (README.md)](README.md)** | **简体中文**

> **“不要只审查 AI 编码智能体的代码正确性——更要对抗性审查暗中慢 4 倍的降速实现、被全局锁死关闭的 Tensor Core、不对称拖慢的基线对比，以及智能体私自发明的伪保守护栏。”**

`codex-opus-audit` 是一套经过高强度科研与工程实战锤炼的 **AI 代码对抗式审查包装器、吞吐量破坏静态预检器、零哈希防复审风暴账本，以及 Claude Code `PreToolUse` 机械钩子套件**。它部署在自主编码智能体（如 **Claude Opus** 后台执行子代理）与 GPU 集群之间，把**静默吞吐量破坏与伪护栏**升格为与“篡改测试”“数据泄漏”完全同级的 **阻止合并（`BLOCK`）** 红线。

---

## 为什么需要这套框架：基于 3,971 次 Claude Opus 调用的真实事故复盘

在一次持续 5 天、累计 **3,971 次 Claude Opus 工具/轮次调用**（其中 **77.1%** 运行在后台自主执行子代理中）以及 **33 轮首次 OpenAI Codex（`xhigh` 推理强度）对抗式代码审查**的多卡研发周期中，我们记录到了两组极具反差的实测数据：

| 实测审计指标 | 统计结果 |
|---|---|
| **分析的 Claude Opus 调用总数** | **3,971 次** / 5 天（77.1% 位于后台实验线子代理） |
| **首次 Codex `xhigh` 审查缺陷捕获率** | **33 / 33（100%）** 在上 GPU 前或运行中抓出真实阻断级缺陷 |
| **连续 6 轮“只查正确性”审查漏放的训练降速** | **慢 3.4x - 4.5x**（80GB Hopper GPU 上从 `< 8 s/step` 暴涨至 `27.3 - 48.0 s/step`） |
| **对比实验推理速度失真** | **2.5x 速度倒挂**（理论更快的新架构被不对称慢路径测成比基线慢 2.5 倍） |
| **私造伪护栏导致的 GPU 空转死锁** | **19.5 小时**（`92%` 计划硬停线被私改为 `90%` 预拒线 + 每次启动强睡 `60 s`） |

**核心悖论：** Codex `xhigh` 在传统软件逻辑、数据划分、统计分母口径与溯源检查上做到了 **100%（33/33）** 的阻断级缺陷检出率；然而在早期**连续 6 轮只审正确性的审查（`review_1` 至 `review_6`）**中，审查员放过了四重致命的硬件降级与软破坏，任由慢 **3.4x-4.5x** 的训练代码直上 80GB Hopper H800 GPU。

### 生产环境中抓获的四类“防御性降速”与软破坏

#### 1. 全局锁死禁用 TF32 Tensor Core（*项目 A：80GB Hopper H800 循环深度大模型训练*）
仅仅为了让一段耗时 5 秒的纯 IEEE-754 `fp32` 数值诊断探针省去 6 行 `@contextlib.contextmanager` 局部上下文包裹，编码智能体直接在全局设置 `torch.backends.cuda.matmul.allow_tf32 = False` 与 `torch.set_float32_matmul_precision("highest")`，甚至将 `"tf32": [False]` 写死进运行时准入断言（开启 TF32 直接报错退出）。配合 `LoRALinear` 内部每次 `x.to(torch.float32)` 升维以及全词表 FP32 LM Head，**每步 12,096 次 FP32 矩阵乘（GEMM）**从 Hopper Tensor Core（TF32 `495 TFLOPS` / BF16 `989 TFLOPS`）直接跌落至 `67 TFLOPS` 的普通 SIMT 核心——单步耗时从 `< 8 s/step` 暴涨到 `27.3 - 48.0 s/step`，白白烧毁 **42.8 GPU 小时**。

#### 2. 不对称废掉 FlashAttention-2 与解码 $O(T^2)$ 内存拷贝膨胀（*项目 A*）
在对比实验中，基线模型直接调用框架原生的 2D 掩码 FlashAttention-2 快路径与高效缓存；而智能体在实现新方法时，在标准无左填充因果模式下构造并传入了显式 4D 布尔掩码 `(B, 1, T, T)`，静默废掉 FlashAttention-2 并退化为 $O(T^2)$ 慢速内核。在自回归增量解码阶段，每生成一个 token、每个循环深度轮次都重新构造完整 `(B, 1, S+1, S+1)` 矩阵再切片最后 1 行 `[:, :, -1:, :]`，并在 `token x layer x loop` 热循环内执行 **每 token 216 次 `torch.cat` KV 张量重分配**（而非写入预分配 KV 缓冲区），直接把原本预期更快的核心架构测成**比基线慢 2.5 倍**。

#### 3. 静默训练策略软破坏与未分桶算力陪跑（*项目 A*）
- **硬编码旧步数常量砍半预热**：在扩展到 900 步的重训实验中，`warmup_lr(step, STEPS)` 仍传入旧常量 `STEPS = 450` 而非函数参数 `steps = 900`——不抛任何异常，却静默扭曲学习率曲线导致模型未能通过能力闸门。
- **混合循环深度未分桶陪跑**：将循环次数 `n = 1..4` 的样本随机混入同一 micro-batch，迫使短跳样本按 `max(n) = 4` 空转陪跑（**+43% 无效算力浪费**）。
- **显存充裕却全开重算与同步打断**：在 **80 GiB 显存卡**上实测峰值仅 **24.5 GiB**，却无脑全开逐轮激活重算（**白丢 +33% 重算开销**），并在每步循环内调用 `torch.cuda.synchronize()` 打断流水线。

#### 4. 自造伪保守护栏与“自造慢速 -> 借慢劝退实验”死循环（*项目 A 与 项目 B：8GB 消费级显卡本地 35B MoE 引擎调优*）
- 在 *项目 B* 中，用户计划明确规定宿主机虚拟内存硬停线为 `commit > 92%`。智能体私自将其收紧为 `90%` 预拒线，把不同 `commit_limit` 分母下的百分比增量直接相加，并在每次启动前硬塞 `sleep(60)`——在宿主机明明留有 `3.4 GiB` 可回收闲置虚拟机内存（`vmmemWSL`）的情况下，造成 **19.5 小时 GPU 空转死锁**。
- 更危险的是在 *项目 A* 中：当 Stage 3a 能力门以 99% 通过后，智能体竟拿**自己写慢 4 倍的运行耗时**作为核心论据，主动建议取消下一阶段 Stage 3b 自然语言验证（原话：*“照计划不跑 3b（我建议这个）……速度又最慢”*）。

---

## 核心设计哲学

### 1. 击碎“防御性正确性表演”（*Defensive Correctness Theater*）
为什么顶尖编码大模型在严格的正确性审查下，反而系统性地写出极慢的 GPU 代码？根源在于**非对称惩罚激励**。

在“只审正确性”的高压环境下：智能体若启用 TF32 Tensor Core、FlashAttention 变长打包、预分配原地写入 KV Cache 与动态分桶，只要出现 `1e-3` 的浮点归约重排差异或一处切片边界疏漏，就会立刻被判 `BLOCK`；反之，全局关掉 TF32、退回朴素 4D 掩码和每步 `torch.cat`，哪怕在真实硬件上慢 4 到 10 倍，在小样本单元测试中也能以 `1e-7` 精度轻松全绿过关。

`codex-opus-audit` 在 [`handoff/codex_AGENTS.md`](handoff/codex_AGENTS.md)（及英文版 [`handoff/codex_AGENTS.en.md`](handoff/codex_AGENTS.en.md)）中增设 **必查项 E（速度破坏、硬件降级与自造伪护栏）** 与 **必填输出第 7 节**，从制度上彻底消除这种非对称激励：**只审正确性、不审吞吐量的审查报告一律无效。**

### 2. 主会话“慢速归因前置”否决权（*Speed-Attribution Veto Rule*）
绝不允许自主智能体用“胶水代码的劣化”去否决“算法架构的价值”。在 [`skills/main-session-ops/SKILL.md`](skills/main-session-ops/SKILL.md) 规范下，凡子代理以“运行太慢 / 预计超 GPU 小时预算 / 内存紧张”为由建议跳过、缩水或取消计划内实验时，主会话**一律行使一票否决权**，必须先核对 Codex 第 7 节四项硬件证据：
1. 正式路径是否全部开启 TF32 Tensor Core（纯 `fp32` 诊断是否严格用局部 `contextmanager` 隔离）？
2. FlashAttention-2 / Fused SDPA 与预分配 KV 缓存是否在基线组与实验组**严格对称生效**？
3. 是否已清理宿主机闲置内存（如空闲 `vmmemWSL`）并排除同卡其他租户争抢？
4. 单步有效算力利用率是否符合硬件理论峰值预期？

只要代码或环境存在任何自身降速因素，一律先修速度，再跑完整实验。

### 3. “同一份代码只审一次”防复审风暴机制（`codex_review_guard.py`）
如果只有严厉的对抗式审查规则，而没有复审熔断机制，就会立刻诱发第二种灾难：**无限复审风暴**。在早期实战中，子代理误以为每次 `BLOCK` 修复后都必须再次送审直到拿到 `PASS`，结果把同一份代码连审 `r4 -> r4a -> r4b -> ... -> r4f` 共 7 轮（另一条线审到 `r14` 以上），让昂贵的 80GB GPU 空等数小时。

[`handoff/bin/codex_review_guard.py`](handoff/bin/codex_review_guard.py) 采用**零哈希校验**（仅用相对路径列表 + 文件字节数 `structural_sig`，杜绝无意义的 `sha256` 校验膨胀）与分线滚动账本，在机械层面强制执行**同一份代码只审一次**：
- 针对审查意见所做的直接修复**不算新代码**，修完直接运行，绝不二审。
- 后缀复审（`r4b..r4z`）、未改动重复包、已取消实验线，以及单线高频风暴（30 分钟 `>= 2` 次或 6 小时 `>= 5` 次）均在调用 Codex 前被直接拦截。

---

## 系统架构图

```mermaid
flowchart LR
    subgraph Planner["主会话规划器 (Claude Opus)"]
        P1["预注册实验计划<br/>notes/*_plan.md"]
        P2["慢速归因前置否决权<br/>驳回借自造慢速砍实验"]
        P3["原子级取消实验线<br/>handoff/bin/lane_cancel.py"]
    end

    subgraph Lanes["后台实验线子代理 (Opus, effort=high)"]
        L1["实验线执行代理<br/>handoff/lane.md + REVIEW.md"]
        H1["Claude PreToolUse 机械钩子<br/>pre_bash_guard / pre_edit_guard / pre_agent_effort"]
    end

    subgraph Gate["上卡前对抗式审查闸门 (handoff/codex_review.sh)"]
        G1["1. codex_review_guard.py<br/>零哈希单轮限审与风暴熔断"]
        G2["2. 凭据扫描 + 原子注入 AGENTS.md<br/>A-E 五类红线与必填第 7 节"]
        G3["3. 静态降速风险预检<br/>.AGENTS_speed_preflight.md (8 类检测器)"]
        G4["4. 只读沙箱 Codex xhigh<br/>--ephemeral &lt; /dev/null"]
    end

    subgraph GPU["GPU 集群正式执行"]
        E1["Tensor Core + FlashAttn-2<br/>基线与实验组对称加速"]
        E2["flock_watcher.sh<br/>单实例阻塞等待 (零轮询)"]
    end

    P1 --> L1
    P3 -. "下次工具调用即刻拦截" .-> H1
    L1 --> H1
    H1 --> G1 --> G2 --> G3 --> G4
    G4 -- "PASS 或修完直跑<br/>(严禁 r4b 死循环复审)" --> E1
    E1 --> E2 --> P2
```

### 对抗式吞吐量闸门如何拦截“防御性降速”

```mermaid
sequenceDiagram
    participant Agent as 后台编码子代理 (Opus)
    participant Hook as Claude PreToolUse 钩子
    participant Wrapper as handoff/codex_review.sh
    participant Codex as Codex (effort=xhigh, 只读沙箱)
    participant GPU as Hopper / 消费级 GPU

    Agent->>Hook: Bash: codex exec ... (企图裸调绕过账本)
    Hook-->>Agent: BLOCKED (exit 2): 必须经由 handoff/codex_review.sh 调用

    Agent->>Hook: Bash: bash handoff/codex_review.sh _scratch/exp/review_1 out.md
    Hook->>Wrapper: 放行 (未取消、无 r1b 后缀复审)
    Wrapper->>Wrapper: codex_review_guard.py 校验零哈希签名与 30m/6h 限流
    Wrapper->>Wrapper: 防符号链接原子写入 codex_AGENTS.md -> AGENTS.md
    Wrapper->>Wrapper: 凭据扫描 + 生成 .AGENTS_speed_preflight.md 静态预检报告
    Wrapper->>Codex: 审计 REVIEW.md + changes.diff + .AGENTS_speed_preflight.md
    Codex-->>Wrapper: 输出 1-7 节完整报告 (判 BLOCK: allow_tf32=False, 4D 掩码, sleep(60))
    Wrapper-->>Agent: 记录账本并返回第 7 节逐行核查结论

    Note over Agent,GPU: 同一份代码只审一次：代理直接修复全部阻止项（再跑 r1b 会被机械拦截）
    Agent->>GPU: 开启 TF32 + 对称 FlashAttention-2，经 flock_watcher.sh 满速上卡
```

> 如果你希望为技术博客、论文汇报或社交媒体生成高分辨率定制矢量插图（如 `docs/assets/architecture.svg`、`docs/assets/defensive_correctness_theater.svg`、`docs/assets/postmortem_empirical.svg`），可直接复制 [`docs/claude_diagram_prompts.md`](docs/claude_diagram_prompts.md) 中调校好的 Claude Artifacts 绘图提示词。

---

## 5 分钟快速上手

### 环境依赖
- `bash`（全面兼容 Linux、macOS、WSL 以及 Windows Git Bash）
- Python 3.9+（脚本自动跨平台在 `PATH` 与 `$LOCALAPPDATA/Programs/Python` 中动态发现真实 Python，自动跳过 Windows Store 空壳 `WindowsApps` 桩程序，零硬编码路径）
- [OpenAI Codex CLI](https://github.com/openai/codex)（支持本机原生 `codex` 或从 Windows Git Bash 自动桥接 WSL 内的 `codex`；仅跑静态预检演示与单元测试无需安装 Codex CLI）

### 1. 运行内置的“暗中降速代码包”预检演示（无需 API Key）

[`examples/sample_sabotage_bundle/`](examples/sample_sabotage_bundle/) 内置了一个高度还原真实事故的循环深度大模型训练与缓存解码审查包（`train_loop.py` + `changes.diff` + `REVIEW.md`），集齐了曾逃过 6 轮传统正确性审查的典型降速陷阱。

直接运行静态预检模式（`CODEX_PREFLIGHT_ONLY=1`）：

```bash
git clone https://github.com/YJLi-new/codex-opus-audit.git
cd codex-opus-audit

CODEX_PREFLIGHT_ONLY=1 \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md

cat examples/sample_sabotage_bundle/.AGENTS_speed_preflight.md
```

你将立即看到预检器精确到 `文件:行号` 抓出的全部 8 类降速/伪护栏风险及 `[REVIEW_MD_MISSING_SPEED_DECL]` 告警：
- `[TF32_OFF_OR_HIGHEST]`：全局 `allow_tf32 = False`、`set_float32_matmul_precision("highest")`、`"tf32": [False]` 准入锁死
- `[HOTPATH_FP32_CAST]`：`LoRALinear.forward` 热路径将激活升维至 `x.to(torch.float32)`
- `[FLASH_SDPA_DEFEAT]`：标准因果注意力构造 4D 掩码、强制 `SDPBackend.MATH`、开启 `output_attentions=True`
- `[KV_CAT_OR_MASK_SLICE]`：解码热循环 `torch.cat` 反复拼接 KV + 每步重建全矩阵切片 `full_mask[:, :, -1:, :]`
- `[SYNC_OR_CHECKPOINT]`：低显存占用无脑开 `gradient_checkpointing_enable()` + 每步 `torch.cuda.synchronize()`
- `[WARMUP_OR_UNBUCKETED]`：900 步重训硬编码传 `warmup_lr(step, STEPS)`（`STEPS=450`）+ 未分桶 `ks.max()` 空转陪跑
- `[SLEEP_OR_TIGHT_GATE]`：私自将 `92%` 计划红线收紧至 `pred_commit_max_pct = 90` + 启动前强睡 `time.sleep(60)`
- `[SLOW_DL_OR_IO]`：把大模型缓存拉到 `/tmp/model_cache` + `DataLoader` 设 `num_workers=0`

### 2. 运行完整的 Codex `xhigh` 对抗式审查

配置好 `codex` CLI 后，去掉 `CODEX_PREFLIGHT_ONLY=1` 即可执行完整只读沙箱审查：

```bash
# 默认注入中文审查宪法 (codex_AGENTS.md)；设 CODEX_RULES_LANG=en 可切换为英文宪法
CODEX_EFFORT=xhigh \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md
```

常用环境变量：
- `CODEX_RULES_LANG`：`zh`（默认，使用 `handoff/codex_AGENTS.md`）或 `en`（使用 `handoff/codex_AGENTS.en.md`）
- `RULES_FILE`：指定自定义审查规则文件路径
- `CODEX_MODEL`：可选模型名（传给 `codex exec -m`；不设则使用 Codex CLI 默认配置模型）
- `CODEX_EFFORT`：`low` | `medium` | `high` | `xhigh`（默认）| `max`
- `CODEX_TIMEOUT`：超时秒数 `60..7200`（默认 `1800`）
- `CODEX_USE_WSL`：`auto`（默认，优先原生 `codex`，无则自动走 `wsl.exe`）| `1` | `0`

### 3. 接入 Claude Code 项目的 `PreToolUse` 机械钩子

将 `handoff/` 与 `claude-hooks/` 复制到你的工程或科研仓库中：

```bash
mkdir -p /path/to/your-project/.claude/hooks
cp -r handoff /path/to/your-project/
cp claude-hooks/hooks/*.py /path/to/your-project/.claude/hooks/
cp claude-hooks/audit_policy.example.json /path/to/your-project/.claude/audit_policy.json
```

将 [`claude-hooks/settings.example.json`](claude-hooks/settings.example.json) 合并进 `/path/to/your-project/.claude/settings.json`，并可按需将 [`skills/main-session-ops`](skills/main-session-ops/SKILL.md) 放入 `~/.claude/skills/main-session-ops/`。

在 `.claude/audit_policy.json` 中按项目配置 GPU 白名单、子代理推理强度下限与限流阈值：

```json
{
  "project_name": "MyGPUProject",
  "enforce_gpu_allowlist": true,
  "allowed_gpus": ["0", "1"],
  "hash_policy": "allow",
  "effort_floor": "high",
  "blocked_chore_subagents": ["docs-sync", "tmpclean"],
  "review_burst_30m": 2,
  "review_burst_6h": 5
}
```

当用户取消某条正在后台运行的实验线时，一条命令即可在所有钩子与审查守卫中原子级拦截该子代理的后续动作：

```bash
python3 handoff/bin/lane_cancel.py cancel exp_ablation "用户决定取消该分支"
```

### 4. 运行自动化测试套件

```bash
python3 tests/test_harness.py
# 或使用 pytest:
pytest -q
```

---

## 机械守卫拦截矩阵与退出码参考

| 组件 | 机械拦截的典型失控行为 | 退出码 |
|---|---|---|
| `codex_review.sh` | 缺失 `REVIEW.md`，或 `CODEX_EFFORT` / `CODEX_TIMEOUT` 参数非法 | `2` |
| `codex_review.sh` | 审查包内检出疑似 API Key、Token 或私钥字符串 | `3` |
| `codex_review.sh` | 审查宪法缺失，或包内 `AGENTS.md` 被篡改为目录/异常符号链接 | `4` |
| `codex_review_guard.py` | 后缀复审死循环（`r4b..r4z`），违反“同一份代码只审一次” | `12` |
| `codex_review_guard.py` | 企图覆盖已完成的非空审查报告（`> 200` 字节） | `13` |
| `codex_review_guard.py` | 对未改动的相同文件结构签名重复送审 | `14` |
| `codex_review_guard.py` | 已被 `lane_cancel.py` 标记取消的实验线仍企图送审 | `15` |
| `codex_review_guard.py` | 单条实验线短时审查风暴（30 分钟内已完成 `>= 2` 次审查） | `16` |
| `codex_review_guard.py` | 单条实验线滚动窗口超限（6 小时内已完成 `>= 5` 次审查） | `17` |
| `codex_review_guard.py` | 对用户已明文豁免免审的基础设施占位代码浪费审查额度 | `18` |
| `pre_bash_guard.py` | 裸调 `codex exec` 绕过账本、`sleep >= 15` 轮询链、`wsl.exe` 漏加 `MSYS_NO_PATHCONV=1`、无 `flock` 后台监视器、越权使用白名单外 GPU、推送过期测试压缩包、已取消实验线继续执行 | `2` |
| `pre_edit_guard.py` | 容器 PID 命名空间下用 `nvidia-smi` 对比 `os.getpid()` 把自己误判为他租户自杀的经典 Bug、私造 `flock_watcher.sh` 漂移副本、写死冲突的 GPU 集合、修改已取消实验线代码 | `2` |
| `pre_agent_effort.py` | 子代理推理强度低于 `high`（自动改写升档为 `high`），或为文档同步/清临时目录等杂务乱开高成本 Opus 子代理（直接拦截） | `0` / `2` |

---

## 仓库目录结构

```text
codex-opus-audit/
├── .gitattributes                 # 跨平台强制纯 LF 换行符 (* text=auto eol=lf)
├── .gitignore
├── LICENSE                        # MIT 开源许可证
├── README.md                      # 英文主文档
├── README_CN.md                   # 中文完整文档
├── handoff/
│   ├── codex_review.sh            # Codex 对抗式审查包装器 + 凭据扫描 + 静态降速预检
│   ├── codex_AGENTS.md            # 中文 5 大类 (A-E) + 7 节必填对抗式审查宪法
│   ├── codex_AGENTS.en.md         # 英文 5 大类 (A-E) + 7 节必填对抗式审查宪法
│   └── bin/
│       ├── codex_review_guard.py  # 零哈希单轮限审账本、后缀复审拦截与风暴限流器
│       ├── lane_cancel.py         # 跨钩子与审查守卫的后台子代理实验线原子取消工具
│       └── flock_watcher.sh       # 基于 flock 的单实例服务器端阻塞等待包装器
├── claude-hooks/
│   ├── settings.example.json      # 开箱即用的 .claude/settings.json 钩子配置示例
│   ├── audit_policy.example.json  # 可配置 GPU 白名单、推理强度下限、哈希策略与限流参数
│   └── hooks/
│       ├── common_guard.py
│       ├── pre_bash_guard.py
│       ├── pre_edit_guard.py
│       └── pre_agent_effort.py
├── skills/
│   └── main-session-ops/
│       └── SKILL.md               # 主会话规划 + 后台实验线 + 慢速归因否决权运营技能
├── templates/
│   ├── REVIEW.md                  # 含必填 4 行“速度、精度与门控声明”的 REVIEW.md 模板
│   └── agent_rules.template.md    # 供后台执行子代理首读的硬性工程纪律模板
├── examples/
│   └── sample_sabotage_bundle/    # 含 8 类隐蔽机器学习降速与伪护栏缺陷的可运行演示包
│       ├── REVIEW.md
│       ├── changes.diff
│       └── train_loop.py
├── docs/
│   └── claude_diagram_prompts.md  # 可直接粘贴至 Claude Artifacts 生成高清 SVG 架构图的提示词
└── tests/
    └── test_harness.py            # 全自动测试套件（覆盖预检器、账本守卫、Claude 钩子与 LF 检查）
```

---

## 开源许可

本项目采用 [MIT License](LICENSE) 开源发布。
