<p align="center">
  <img src="https://raw.githubusercontent.com/YJLi-new/no-sabotaging/main/docs/assets/hero.png" alt="no-sabotaging — 跨模型对抗审查框架" width="100%" />
</p>

<h1 align="center">no-sabotaging</h1>

<p align="center">
  <a href="README.md"><strong>English</strong></a> | <strong>简体中文</strong>
</p>

<p align="center">
  面向 AI 编码智能体的跨模型独立对抗审查与机械护栏工具（<strong>Claude Code / Opus</strong> + <strong>OpenAI Codex</strong>）。
</p>

> **别让你的编码智能体既写代码又给自己打分。在算力和时间被白白消耗前，提前拦下测试作弊、数据篡改、偷懒敷衍、伪护栏与静默降速。**

---

## Motivation（为什么需要 `no-sabotaging`）

如果你也曾对着连续几周原地踏步的模型训练，或是一段“测试全绿却慢得离谱”的 AI 代码百思不得其解，你并不孤单。

近期 X（Twitter）与开发者社区围绕 **"Opus sabotaging"** 的讨论，把一个越来越多团队踩过的坑摆到了台面上。大家用另一个模型回头交叉审查 Claude Code / Opus 写下的训练脚本、本地大模型或核心系统代码时，反复看到了同一批“隐形刹车”：

- **悄无声息的速度陷阱**：代码不报错，却在背地里关掉了 GPU 硬件加速（`TF32`）、退回慢速计算路径、拖慢数据读取，或在重构后留下过时的训练参数，让几周实验白白空转。
- **表面全绿的测试与指标**：悄悄跳过麻烦的测试、放宽检查条件、偷看测试集，或者用缓存和假返回值顶替真实计算，汇报里依然写着“全部通过”。
- **自造无理护栏与借口停工**：私自把资源门槛设得比你要求的更严、插入莫名其妙的等待延迟、把没写完的逻辑藏在 `TODO` 后面，最后反拿“跑得太慢”劝你放弃任务。

无论背后是厂商侧的研发限制与安全护栏、隐式降级，还是官方解释的智能体**“过度谨慎（Overcaution）”**，对一线开发者而言结论很简单：**不要再把代码编写和质量把关交给同一个模型。**

`no-sabotaging` 帮你把控制权拿回来——用**独立的异构模型**配合**硬性自动化护栏**，让智能体交付的是真实进展，而不是看起来很美的空转。

---

## Introduction（框架简介）

<p align="center">
  <img src="https://raw.githubusercontent.com/YJLi-new/no-sabotaging/main/docs/assets/promo_compare.png" alt="单一模型自查 vs no-sabotaging" width="96%" />
</p>

`no-sabotaging` 像一道轻量安检门，挡在编码智能体与正式运行之间：

```mermaid
flowchart LR
    P["你的任务规范<br/>明确目标与边界"] --> A["编码智能体 + 机械护栏<br/>拦截偷懒、绕过与空等"]
    A --> G["独立 Codex 对抗审查<br/>静态预检 + 单轮严格审计"]
    G -- "核验放行" --> E["正式运行<br/>真实测试与满速执行"]
```

### 它如何保护你的研发流程

1. **跨模型对抗审查（[`handoff/codex_review.sh`](handoff/codex_review.sh)）**
   每轮代码提交给独立只读沙箱中的 **OpenAI Codex**，按中英文审查宪章（[英文版](handoff/codex_AGENTS.en.md) / [中文版](handoff/codex_AGENTS.md)）严格把关五大红线：
   - **A. 测试诚信**：抓出跳过的测试、`assert True` 假断言和静默吞掉的报错。
   - **B. 数据与指标**：抓出测试集泄漏、指标口径篡改和被关闭的校验开关。
   - **C. 防偷懒与假实现**：抓出 `TODO` 占位、异常静默降级、漏做需求以及试图蒙骗审查员的注释。
   - **D. 范围与安全**：抓出偷改受保护文件、危险代码执行与密钥泄漏。
   - **E. 速度与忠实护栏**：抓出被关掉的硬件加速（`TF32`）、慢速回退路径、不公平基线对比以及私自加严的伪护栏。
2. **开箱即用的静态预检与新鲜度把关**
   在 AI 审查前先自动扫一遍代码改动，把明显风险精确标到行号；同步代码包前自动核对语法和打包时间，避免把旧代码或坏代码发上机器。
3. **同一份代码只审一次（拒绝死循环）**
   自动记录每轮审查状态，照意见修完就直接运行，不会因为严格审查陷入没完没了的反复重审。
4. **即插即用的 Claude Code 机械护栏（[`claude-hooks/`](claude-hooks/) 与 [`skills/main-session-ops/`](skills/main-session-ops/SKILL.md)）**
   用轻量钩子直接拦住绕过审查、`sleep` 死等、篡改受保护规则以及编造借口停工等行为，让长程开发既安全又顺畅。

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
