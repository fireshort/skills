# 🛠️ Agent Skills

一组可复用的 **AI Agent 技能**（Skills），旨在增强 AI 编程助手的能力。

Skills 是一种结构化的指令集，可以被 AI Agent 加载并执行，从而在特定场景下提供更专业、更高效的工作流。

## ✨ 特性

- **按说明安装** — 将 skill 文件夹复制到 Agent 的 skills 目录，再按各 skill 的依赖说明完成配置
- **结构化定义** — 每个 skill 使用 YAML frontmatter + Markdown 格式，清晰定义触发条件和执行步骤
- **可组合** — 不同 skill 可以在工作流中相互配合
- **平台边界明确** — 各 skill 分别声明支持的平台、运行时和前置依赖

## 📦 可用 Skills

| Skill | 说明 |
|-------|------|
| [dual-review](./dual-review/) | 支持 Claude Code、Codex 和 Antigravity，合并宿主内部评审与另一产品的独立意见；外部评审第一候选识别到受支持的限额错误且第二候选可用时，自动改用第二候选 |
| [english-learning-card-image](./english-learning-card-image/) | 英语好句双语配图学习卡：生成、定向编辑、评估与提示词，强调清新风格、准确文字和记忆锚点 |
| [xibin-douyin-script-extractor](./xibin-douyin-script-extractor/) | 抖音口播文案提取 — 把抖音视频链接转成带时间戳的文案 txt/json，支持火山引擎豆包、SenseVoice、faster-whisper 三种 ASR 后端 |

## 🚀 快速开始

### 安装

#### dual-review 的外部评审

三个宿主都需要 Python 3.10+ 解析配置，Windows 需要 CPython 3.12.4+。使用 Codex CLI 入口需 Python 3.11+。只安装实际选用的外部客户端，内部评审仍由宿主提供。

| 宿主键 | 默认第一候选 | 默认第二候选 |
|---|---|---|
| `codex` | Kiro CLI · Claude Opus 5.5 High | agy · Gemini 4 Neon High |
| `claude-code` | Codex 插件 | agy · Gemini 4 Neon High |
| `antigravity` | Codex CLI | Claude Code CLI |

**从旧版升级**时请注意，Codex 的首选已从 Claude Code 改为 Kiro。Kiro 和 agy 的进程保护当前只支持 Windows。macOS、Linux 或未安装 Kiro 的 Codex 用户，可在下方个人配置中使用 `{"codex":[{"provider":"claude-code"}]}` 保留原来的首选，否则只能完成内部评审。

**修改个人偏好**时，在 `~/.config/dual-review/config.json` 写入要替换的宿主数组。未指定的宿主沿用[内置默认配置](dual-review/config.default.json)。例如将 Codex 的候选顺序对调，或只保留数组中的一项。

```json
{
  "codex": [
    {"provider": "agy", "model": "gemini-4-neon-high"},
    {"provider": "kiro-cli", "model": "claude-opus-5.5", "effort": "high"}
  ]
}
```

想沿用以前的 Claude Code 首选，可将第一项改为 `{"provider":"claude-code"}`，第二项如需使用 agy，请一并改成默认配置中的 agy 项。个人配置独立于技能安装目录。恢复某宿主的默认值只需移除该键。仓库内的同名个人配置不会生效。

**临时指定**时直接说“这次用 agy 评审”。本轮只使用指定的一项，保留个人文件。可从仓库根目录预览解析结果，不调用模型。

```bash
python dual-review/scripts/review_config.py --host codex
python dual-review/scripts/review_config.py --host codex --only agy
python dual-review/scripts/review_config.py --host codex --override-json '[{"provider":"claude-code"}]'
```

每个数组包含一至两个不同产品，不能选宿主自己。禁止自定义命令、权限参数和 `auto` 模型名。配置有误时报告错误并保留内部评审。每轮固定顺序，仅第一项明确限额且清理完成时尝试第二项一次。未安装、未登录、超时、模型不可用均不会切换。Kiro 和 agy 的额度判据有合成测试，尚未用真实限额验证。

| provider | 配置与前置条件 |
|---|---|
| `kiro-cli` | 必填 `model` 和 `effort`（low、medium、high、xhigh、max，具体以模型支持为准）。安装并登录 [Kiro CLI](https://kiro.dev/docs/cli/headless/)，用 `kiro-cli chat --list-models --format json` 查看 ID。Windows 也检查 `%LOCALAPPDATA%/Kiro-Cli/kiro-cli.exe`。本机验证版本 3.10.2。 |
| `agy` | 仅 Windows。必填 `model`，档位包含在 `agy models` 列出的完整 slug 中。安装并登录，权限模式须为 request-review 或 strict，不能有 permissions.allow 放行项。 |
| `claude-code` | 可选 `model`、`effort`。需要已登录的原生 Claude Code，使用 `claude --version`、`claude --help` 核实 safe mode、dontAsk 和空工具列表。 |
| `codex-cli` | 可选 `model`、`effort`，未指定的字段沿用 CODEX_HOME 下 config.toml 的顶层设置。安装并登录 [Codex CLI](https://learn.chatgpt.com/docs/developer-commands?surface=cli)。Windows 使用原生 codex.exe。 |
| `codex-plugin` | 仅 Claude Code，不接受模型选项。安装 OpenAI Codex 插件并运行 `/codex:setup`。可手动运行 `/codex:rescue --wait "只回答 OK，不修改文件"` 验证。 |

插件按授权范围自行读取仓库。其他入口只提供预检通过的快照，排除凭据、数据库、用户数据、生产日志和无关私有内容。Kiro 使用无工具的 V2 agent 和独立临时目录，核实模型、档位及回执后清理会话。强杀可能遗留含快照的临时目录，用 `python dual-review/scripts/run_kiro_review.py sweep --older-than 86400` 检查过期状态，与 agy 共用清理协议。客户端沿用本机登录环境，不能保证操作系统级隔离。详见[调用与故障处理](dual-review/SKILL.md)。

修改后运行 `python -m unittest discover -s dual-review/tests`、`python dual-review/scripts/run_claude_review.py self-test` 和 `python dual-review/scripts/run_antigravity_review.py self-test`。安装或升级客户端后用合成内容验证所选入口。Windows 已实测 Kiro 与 agy，Antigravity 宿主下的 Claude 后台进程仍需对应环境验证。

#### 安装位置

Antigravity 使用工作区的 `.agents/skills/` 或全局 `~/.gemini/config/skills/`，见 [Antigravity 官方文档](https://antigravity.google/docs/skills)。

Claude Code 与 Codex 的个人 skill 目录不同：Claude Code 使用 `~/.claude/skills`，Codex 使用 `$HOME/.agents/skills`。建议只保留一份仓库，再把目标 skill 链接到两个宿主：

```bash
git clone https://github.com/fireshort/skills.git ~/skills-public
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s ~/skills-public/dual-review ~/.claude/skills/dual-review
ln -s ~/skills-public/dual-review ~/.agents/skills/dual-review
```

两个宿主都支持扫描到 skill 目录的符号链接。只使用一个宿主时，只创建对应链接即可。也可以复制文件夹，但更新仓库后要重新同步：

```bash
mkdir -p ~/.claude/skills/dual-review ~/.agents/skills/dual-review

# Claude Code
cp -R dual-review/. ~/.claude/skills/dual-review/

# Codex
cp -R dual-review/. ~/.agents/skills/dual-review/
```

Windows 推荐使用无需开发者模式或管理员权限的目录联接；若选择 `SymbolicLink`，通常需要开启开发者模式或使用管理员终端：

```powershell
New-Item -ItemType Directory -Force -Path "$HOME/.claude/skills", "$HOME/.agents/skills"
New-Item -ItemType Junction -Path "$HOME/.claude/skills/dual-review" -Target "$HOME/skills-public/dual-review"
New-Item -ItemType Junction -Path "$HOME/.agents/skills/dual-review" -Target "$HOME/skills-public/dual-review"
```

### Skill 目录结构

每个 skill 是一个独立的文件夹，至少包含一个 `SKILL.md` 文件：

```
skills/
├── dual-review/
│   ├── SKILL.md          # skill 定义文件（必需）
│   ├── config.default.json # 各宿主默认候选
│   ├── scripts/          # 配置解析及外部评审 helper
│   └── tests/            # 离线回归
├── another-skill/
│   ├── SKILL.md
│   ├── scripts/          # 辅助脚本（可选）
│   ├── examples/         # 示例文件（可选）
│   └── resources/        # 资源文件（可选）
└── README.md
```

### SKILL.md 格式

```markdown
---
name: skill-name
description: 简短描述，Agent 据此判断何时触发此 skill
---

# Skill 标题

详细的执行步骤和说明...
```

- **name** — skill 的唯一标识符
- **description** — 用于 Agent 匹配和触发判断的描述文字，建议包含关键触发词

## 🤝 贡献

欢迎贡献新的 skill！请遵循以下步骤：

1. Fork 本仓库
2. 创建你的 skill 分支：`git checkout -b skill/your-skill-name`
3. 在项目根目录下创建新的 skill 文件夹，包含 `SKILL.md`
4. 提交你的更改：`git commit -m 'feat: 添加 your-skill-name skill'`
5. 推送到你的分支：`git push origin skill/your-skill-name`
6. 提交 Pull Request

### 贡献指南

- 每个 skill 应当职责单一、目标明确
- `SKILL.md` 中的 `description` 要包含足够的触发词，方便 Agent 自动匹配
- 执行步骤应详细且无歧义
- 如有平台差异，请做好适配说明

## 📄 许可证

本项目采用 [MIT 许可证](./LICENSE) 开源。
