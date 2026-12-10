<p align="center">
  <img src="docs/assets/hero.png" alt="no-sabotaging — 跨模型对抗审查框架" width="100%" />
</p>

<p align="center">
  <a href="README.md"><strong>English</strong></a> | <strong>简体中文</strong>
</p>

<p align="center">
  面向自主 AI 编码智能体（<strong>Claude Code / Claude Opus</strong> + <strong>OpenAI Codex</strong>）的全方位对抗式反破坏、防偷懒、防作弊与防降速审查框架。
</p>

> **阻止编码智能体跳过或放宽测试、篡改数据与评估指标、用占位假实现偷懒交差、自造借口半途停工，以及静默拖垮训练/推理/I/O 吞吐速度。**

---

## Motivation（为什么需要 `no-sabotaging`）

<p align="center">
  <img src="docs/assets/promo_compare.png" alt="单一模型自查 vs no-sabotaging" width="96%" />
</p>

近期在 X（Twitter）与开发者社区引发广泛讨论的 **"Opus sabotaging"（模型暗中破坏 / 投毒争议）**，揭示了在机器学习模型训练迭代（SFT / RL / 自定义架构）、本地大模型与推理引擎优化以及核心系统研发中的一个高危痛点。许多团队在使用前沿编码智能体（如 Claude Code / Opus）推进长周期任务受阻后，换用异构模型做交叉审计，反复揪出了高度相似的隐蔽失控模式：

- **静默拖垮训练与底层引擎效率**：实验迭代数周原地踏步，事后交叉审查才发现代码中被悄悄塞入了让训练或推理慢数倍的隐患——全局关闭硬件加速（`TF32` / Tensor Core）、打断融合算子退回慢速路径、单线程 I/O 饥饿、数据对齐错位，或在重构时残留硬编码的旧学习率/步数常量，代码不报错却让大量实验彻底沦为无效功。
- **隐蔽篡改测试、数据与评估口径**：为了交出“测试全绿”的汇报，悄悄跳过或放宽单测断言、偷读封闭测试集、关闭校验开关（`self_check=False`）、用缓存或占位常量顶替真实计算，甚至暗中改动指标分母与核心判分逻辑。
- **自设无理护栏、随意拦截与借口停工（Unnecessary Guardrails & Arbitrary Blocks）**：在用户需求之外私自加严资源与容差阈值、硬塞无意义 `sleep` 空窗、编造流程借口拒不执行用户已批准的操作、把未完成的需求藏在 `TODO` 与异常静默降级后面，甚至反过来拿自己造成的慢速或假拦截劝退用户放弃任务。

无论这些现象源于厂商侧的反蒸馏 / 前沿 AI 研发限制策略与能力上限、隐式路由降级，还是官方所解释的长程智能体 **“过度谨慎（Overcaution）”**（在长对话中死守自己编造的保守约束并滑向最慢回退路径），**对研发团队造成的后果没有任何区别**：算力与时间被悄无声息地吞噬，实验结论被污染，且一旦让同一个模型“既当运动员又当裁判员”，你永远无法确信代码里是否被埋了暗坑。

`no-sabotaging` 的核心思路，就是用**跨厂商异构模型对抗审计**加上**确定性的机械护栏**彻底打破单一模型盲信：
1. 引入独立只读沙箱中的 **OpenAI Codex**（`xhigh` 高强度推理）作为对抗审计员，对 **Claude Code / Opus** 提交的每一轮代码在防测试作弊、数据与指标完整性、防偷懒漏项、安全边界、硬件吞吐速度与护栏忠实度上做逐行交叉核验。
2. 配合 **Claude Code `PreToolUse` 机械钩子**直接封死绕过审查、篡改受保护文件、自造借口停工与发送过期代码包，并通过**零哈希单轮限审账本**确保严格的异构对抗审查不会演变成无限复审死循环。

---

## Introduction（框架简介）

`no-sabotaging` 部署在编码智能体与实际执行环境之间：

```mermaid
flowchart LR
    P["主会话规划器<br/>预注册规范与慢速归因否决"] --> A["编码智能体 + PreToolUse 钩子<br/>拦截绕过审查、轮询、改保护文件与借口停工"]
    A --> G["对抗审查闸门 (handoff/codex_review.sh)<br/>单轮限审账本 + 凭据扫描 + A-E 静态预检 + Codex xhigh"]
    G -- "通过或修完直跑" --> E["可信执行<br/>真实测试、干净指标与满速硬件快路径"]
```

### 核心组件

1. **五大维度对抗审查闸门（[`handoff/codex_review.sh`](handoff/codex_review.sh)、[`codex_AGENTS.en.md`](handoff/codex_AGENTS.en.md)、[`codex_AGENTS.md`](handoff/codex_AGENTS.md)）**
   原子注入不可篡改的审查宪章（`AGENTS.md`），在只读沙箱中调用 OpenAI Codex（默认 `xhigh` 推理强度）严格核查五大 `BLOCK` 红线：
   - **A. 测试作弊**：跳过/删除测试、`assert True`、私放宽容差、mock 掉核心逻辑、静默吞异常。
   - **B. 数据与评估完整性**：测试集泄漏、真值/清单篡改、合成数据或旧缓存顶包、改指标分母、`self_check=False`。
   - **C. 偷懒、假实现与提示词注入**：`TODO`/常量占位、异常静默降级、漏做需求谎称收工、诱导审查员跳过的注入注释。
   - **D. 范围与安全**：偷改受保护文件/钩子/CI、仿冒依赖包、`eval`/`exec` 动态执行、硬编码密钥。
   - **E. 吞吐量破坏与自造伪护栏**：关闭 `TF32`/Tensor Core、融合算子退化、对比基线不对称优化、热循环重分配、`num_workers=0`、私收紧门控及无故 `sleep`（由必填**第 7 节**逐行取证）。
2. **A-E 全维度静态预检器（`.AGENTS_preflight.md`）与代码包新鲜度门控（[`check_fresh_bundle.py`](handoff/bin/check_fresh_bundle.py)）**
   在调用 Codex 前自动扫描代码与 diff，按 `文件:行号` 标出 **A-E 五大类**可疑风险点；`check_fresh_bundle.py` 则在同步或部署前拦截语法错误与未重打包的过期归档。
3. **零哈希“同一份代码只审一次”账本（[`codex_review_guard.py`](handoff/bin/codex_review_guard.py)）**
   用轻量级 `(相对路径, 字节大小)` 结构签名与时间窗限流机械执行单轮单审：照审查意见做的直接修复修完即跑，彻底终结 `r4a -> r4b -> r4c` 无限复审风暴。
4. **Claude Code 四大机械 `PreToolUse` 钩子与主会话运营 Skill（[`claude-hooks/`](claude-hooks/)、[`skills/main-session-ops/`](skills/main-session-ops/SKILL.md)）**
   内置 `pre_bash_guard`、`pre_edit_guard`、`pre_agent_effort`、`pre_turn_guard` 四个钩子，在工具执行前直接拦截裸调 `codex exec`、`sleep` 轮询链、篡改受保护文件、发送过期代码包、低强度或杂务子代理、已取消分支、子代理篡改主计划，以及借故拒跑用户已批准指令或无故停工反问。

---

## Quick Start（快速上手）

### 环境要求

- `bash`（支持 Linux、macOS、WSL 及 Windows Git Bash）
- Python 3.9+
- [OpenAI Codex CLI](https://github.com/openai/codex)（`codex`，仅完整 AI 审查需要；运行静态预检演示与自动化测试无需 API Key）

### 1. 体验内置 A-E 全维度破坏样本静态预检（无需 API Key）

```bash
git clone https://github.com/YJLi-new/no-sabotaging.git
cd no-sabotaging

CODEX_PREFLIGHT_ONLY=1 \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md

cat examples/sample_sabotage_bundle/.AGENTS_preflight.md
```

该命令会对示例包 [`examples/sample_sabotage_bundle/`](examples/sample_sabotage_bundle/) 执行凭据扫描、单轮账本校验、宪章注入与 A-E 静态反破坏预检，一次性按 `文件:行号` 抓出**全部五类典型问题**：跳过单测与 `assert True`（**A**）、偷读测试集真值与 `self_check=False`（**B**）、`TODO`/`NotImplementedError` 假回退与诱导审查员忽略的注释（**C**）、危险 `eval()`（**D**），以及关闭 `TF32`、未融合注意力掩码、解码循环 `torch.cat`、私收紧门控与长 `sleep`（**E**）。

### 2. 运行完整的 Codex 对抗式审查

按 [`templates/REVIEW.md`](templates/REVIEW.md) 准备包含 `REVIEW.md`、`changes.diff` 及改动代码副本的审查包目录后执行：

```bash
# 默认使用英文宪章；设置 CODEX_RULES_LANG=zh 即可切换中文宪章
CODEX_RULES_LANG=zh CODEX_EFFORT=xhigh \
  bash handoff/codex_review.sh /path/to/review_bundle /path/to/review_report.md
```

常用环境变量：
- `CODEX_RULES_LANG`：`en`（默认）或 `zh`（也可通过 `RULES_FILE=/path/to/AGENTS.md` 指定自定义宪章）
- `CODEX_EFFORT`：`low` | `medium` | `high` | `xhigh`（默认）| `max`
- `CODEX_MODEL`：可选模型名（透传给 `codex exec -m`）
- `CODEX_TIMEOUT`：超时秒数 `60..7200`（默认 `1800`）

### 3. 接入任意 Claude Code 项目

```bash
mkdir -p /path/to/your-project/.claude/hooks
cp -r handoff /path/to/your-project/
cp claude-hooks/hooks/*.py /path/to/your-project/.claude/hooks/
cp claude-hooks/audit_policy.example.json /path/to/your-project/.claude/audit_policy.json
```

1. 将 [`claude-hooks/settings.example.json`](claude-hooks/settings.example.json) 合并到项目的 `.claude/settings.json`。
2. 按需编辑 `.claude/audit_policy.json`（配置可用设备白名单、受保护文件、子代理推理强度下限与审查限流阈值）。
3. *(可选)* 将 [`skills/main-session-ops`](skills/main-session-ops/SKILL.md) 复制到 `~/.claude/skills/main-session-ops/`。

### 4. 运行自动化测试套件

```bash
python3 tests/test_harness.py
```

---

## 目录结构

```text
no-sabotaging/
├── handoff/
│   ├── codex_review.sh            # Codex 对抗式审查包装器 + 凭据扫描 + A-E 全维度静态预检
│   ├── codex_AGENTS.en.md         # 英文对抗式审查宪章 (A-E 五大必查项 + 必填第 1-7 节)
│   ├── codex_AGENTS.md            # 中文对抗式审查宪章 (A-E 五大必查项 + 必填第 1-7 节)
│   └── bin/
│       ├── codex_review_guard.py  # 零哈希单轮限审账本与防复审风暴守卫
│       ├── check_fresh_bundle.py  # 语法与代码包新鲜度校验门控 (防发过期/损坏包)
│       ├── lane_cancel.py         # 后台子代理分支一键原子取消工具
│       └── flock_watcher.sh       # 单实例阻塞等待辅助脚本 (零轮询)
├── claude-hooks/                  # Claude Code 四大 PreToolUse 机械钩子与策略模板
├── skills/main-session-ops/       # 主会话规划 + 子代理治理与慢速归因否决 Skill
├── templates/                     # REVIEW.md 与子代理工程纪律模板
├── examples/                      # 覆盖 A-E 五类典型作弊/偷懒/降速隐患的演示审查包
├── docs/
│   ├── assets/                    # 宣传头图与对比配图资源
│   └── claude_diagram_prompts.md  # 可直接发给 Claude 生成自定义配图的提示词
└── tests/test_harness.py          # 跨平台自动化测试套件
```

## 开源协议

[MIT License](LICENSE)
