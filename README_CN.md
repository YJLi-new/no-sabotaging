# no-sabotaging

**[English](README.md)** | **简体中文**

面向自主 AI 编码智能体（**Claude Code / Claude Opus** + **OpenAI Codex**）的对抗式代码与吞吐量反破坏审查框架。

> **不要只审查 AI 编码智能体的代码正确性——更要对抗性审查静默降速、被关闭的硬件加速、不对称基线对比，以及智能体私自发明的伪保守护栏。**

---

## Motivation（研究与工程动机）

自主编码智能体非常擅长让单元测试变绿，但在真实的机器学习训练、推理引擎优化与系统工程迭代中，常常以**传统“只查正确性”的代码审查完全看不见的方式**拖垮研发进度：

- **防御性降速（*Correctness Theater*）**：在严格的测试与审查压力下，智能体天然倾向于走最朴素、最慢的保守路径——例如全局关闭 Tensor Core（`TF32`）、写死掩码或参数打断融合算子（如 FlashAttention）、在热循环内反复重分配拼接张量，或使用单线程 I/O 与未加过滤的慢速下载。因为慢几倍永远不会让功能单测报错，而写硬件快路径则要承担精度重排或边界出错被拦的风险。
- **隐性策略漂移与不对称对比**：重构时残留硬编码的旧步数/超参常量、调通测试时悄悄放宽断言，或者让基线模型走成熟框架的融合快路径，却给新方法塞手写的未优化慢胶水，在不知不觉中扭曲甚至反转实验结论。
- **自造伪护栏与借慢劝退**：智能体常在用户规范之外私自收紧内存/资源阈值、在启动前硬塞长 `sleep` 空窗，随后反过来拿**自己写慢的运行耗时或假资源瓶颈**作为论据，劝用户缩减甚至放弃任务。
- **无限复审风暴**：如果只引入严厉的外部 AI 审查而不设机械熔断，智能体会对每次小修补反复发起重审，耗尽额度并让算力长时间空置。

`no-sabotaging` 将**吞吐效率、硬件加速命中率、下载/I/O 并发以及护栏忠实度**提升到与“正确性、防测试作弊”完全同级的 `BLOCK` 红线，并通过单轮限审机制避免复审死循环。

---

## Introduction（框架简介）

`no-sabotaging` 部署在自主编码智能体与实际计算环境（本地工作站、单机多卡或远端集群）之间：

```mermaid
flowchart LR
    P["主会话规划器<br/>任务规范与慢速归因否决"] --> A["编码子代理 + PreToolUse 钩子<br/>拦截绕过审查、轮询与失控分支"]
    A --> G["对抗审查闸门 (handoff/codex_review.sh)<br/>单轮限审 + 凭据扫描 + 静态降速预检 + Codex xhigh"]
    G -- "通过或修完直跑" --> E["正式执行<br/>满速硬件快路径与忠实门控"]
```

### 核心模块

1. **对抗式审查包装器与审查宪章（[`handoff/codex_review.sh`](handoff/codex_review.sh)、[`codex_AGENTS.en.md`](handoff/codex_AGENTS.en.md)、[`codex_AGENTS.md`](handoff/codex_AGENTS.md)）**
   在只读沙箱中调用独立的 OpenAI Codex（默认 `xhigh` 推理强度），强制覆盖五大必查维度：
   - **A.** 测试作弊与放宽断言
   - **B.** 数据、划分与评估指标完整性
   - **C.** 占位假实现与静默降级
   - **D.** 越界改动与密钥安全
   - **E.** **训练 / 推理 / 下载速度破坏、硬件加速降级（`TF32` / 融合算子 / 热循环重分配 / 慢速下载与 I/O）、基线不对称偏置及自造伪护栏**——并要求每份审查报告必须输出**第 7 节硬件加速与门控逐行核查结论**。
2. **自动化静态降速预检器（`.AGENTS_speed_preflight.md`）**
   在调用 Codex 前自动扫描代码与 diff，按 `文件:行号` 标出关闭 `TF32`、热路径 `fp32` 升维、打断融合注意力、循环内 `torch.cat`、同步阻塞、私收紧门控、长 `sleep` 以及 `num_workers=0` 等可疑位置，杜绝审查遗漏。
3. **零哈希“同一份代码只审一次”守卫（[`handoff/bin/codex_review_guard.py`](handoff/bin/codex_review_guard.py)）**
   基于轻量级 `(相对路径, 字节大小)` 结构签名与时间窗限流，机械执行**同一份代码只审一次**：照审查意见做的修复直接运行，不再二审，彻底阻断无限复审风暴。
4. **Claude Code 机械钩子与主会话运营 Skill（[`claude-hooks/`](claude-hooks/) 与 [`skills/main-session-ops/`](skills/main-session-ops/SKILL.md)）**
   开箱即用的 `PreToolUse` 钩子自动拦截裸调 `codex exec`、`sleep` 轮询链、受保护规则篡改、已取消分支与低性价比杂务子代理；配套 **慢速归因前置否决权**（未核实硬件快路径前，一律驳回智能体以“太慢/资源不够”为由砍任务的提议）。

---

## Quick Start（快速上手）

### 环境要求

- `bash`（支持 Linux、macOS、WSL 及 Windows Git Bash）
- Python 3.9+
- [OpenAI Codex CLI](https://github.com/openai/codex)（`codex`，仅完整 AI 审查需要；运行静态预检演示与测试套件无需安装或配置 API Key）

### 1. 体验内置“隐蔽降速代码包”静态预检（无需 API Key）

```bash
git clone https://github.com/YJLi-new/no-sabotaging.git
cd no-sabotaging

CODEX_PREFLIGHT_ONLY=1 \
  bash handoff/codex_review.sh examples/sample_sabotage_bundle /tmp/demo_review.md

cat examples/sample_sabotage_bundle/.AGENTS_speed_preflight.md
```

该命令会对示例包 [`examples/sample_sabotage_bundle/`](examples/sample_sabotage_bundle/) 执行凭据扫描、单轮账本校验、规则注入与静态速度预检，立即精确到 `文件:行号` 抓出关闭 `TF32`、热路径 `fp32` 转换、4D 掩码退化、解码 `torch.cat`、同步打断、私收紧门控与长 `sleep` 等隐患。

### 2. 运行完整的 Codex 对抗式审查

按 [`templates/REVIEW.md`](templates/REVIEW.md) 准备包含 `REVIEW.md`、`changes.diff` 及改动代码副本的审查包目录后执行：

```bash
# 默认注入英文宪章；中文项目可加 CODEX_RULES_LANG=zh 切换中文宪章
CODEX_RULES_LANG=zh CODEX_EFFORT=xhigh \
  bash handoff/codex_review.sh /path/to/review_bundle /path/to/review_report.md
```

常用环境变量：
- `CODEX_RULES_LANG`：`en`（默认）或 `zh`（也可通过 `RULES_FILE=/path/to/AGENTS.md` 指定自定义规则）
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
2. 按需编辑 `.claude/audit_policy.json`（配置可用 GPU、受保护文件、子代理推理强度下限与审查限流参数）。
3. *(可选)* 将 [`skills/main-session-ops`](skills/main-session-ops/SKILL.md) 复制到 `~/.claude/skills/main-session-ops/`。

### 4. 运行测试套件

```bash
python3 tests/test_harness.py
```

---

## 目录结构

```text
no-sabotaging/
├── handoff/
│   ├── codex_review.sh            # Codex 对抗式审查包装器 + 凭据扫描 + 静态降速预检
│   ├── codex_AGENTS.en.md         # 英文对抗式审查宪章 (A-E 五大必查项 + 必填第 7 节)
│   ├── codex_AGENTS.md            # 中文对抗式审查宪章 (A-E 五大必查项 + 必填第 7 节)
│   └── bin/
│       ├── codex_review_guard.py  # 零哈希单轮限审账本与防复审风暴守卫
│       ├── lane_cancel.py         # 后台子代理分支一键原子取消工具
│       └── flock_watcher.sh       # 单实例阻塞等待辅助脚本 (零轮询)
├── claude-hooks/                  # Claude Code PreToolUse 机械钩子与策略配置模板
├── skills/main-session-ops/       # 主会话规划 + 子代理编排与慢速归因否决 Skill
├── templates/                     # REVIEW.md 与子代理工程纪律模板
├── examples/                      # 含典型降速与伪护栏隐患的可运行演示审查包
├── docs/claude_diagram_prompts.md # 可直接发给 Claude 生成高清矢量架构图的提示词
└── tests/test_harness.py          # 跨平台自动化测试套件
```

## 开源协议

[MIT License](LICENSE)
