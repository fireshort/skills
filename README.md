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
| [dual-review](./dual-review/) | 支持 Claude Code、Codex、Antigravity 和 Kiro，合并宿主内部评审与另一产品的独立意见；外部评审第一候选识别到受支持的限额错误且第二候选可用时，自动改用第二候选 |
| [english-learning-card-image](./english-learning-card-image/) | 英语好句双语配图学习卡：生成、定向编辑、评估与提示词，强调清新风格、准确文字和记忆锚点 |
| [xibin-douyin-script-extractor](./xibin-douyin-script-extractor/) | 抖音口播文案提取 — 把抖音视频链接转成带时间戳的文案 txt/json，支持火山引擎豆包、SenseVoice、faster-whisper 三种 ASR 后端 |

## 🚀 快速开始

### 安装

#### dual-review 的外部评审

四个宿主都需要 Python 3.10+ 解析配置，Windows 需要 CPython 3.12.4+。使用 Codex CLI 入口需 Python 3.11+。只安装实际选用的外部客户端，内部评审仍由宿主提供。

| 宿主键 | 默认第一候选 | 默认第二候选 |
|---|---|---|
| `codex` | Kiro CLI · Claude Opus 5.5 High | agy · Gemini 4 Neon High |
| `claude-code` | Codex 插件 | agy · Gemini 4 Neon High |
| `antigravity` | Codex CLI | Claude Code CLI |
| `kiro` | agy · Gemini 4 Neon High | Codex CLI |

**从旧版升级**时请注意，Codex 的首选已从 Claude Code 改为 `kiro-cli`；新增的 Kiro 宿主默认首选为 `agy`、第二候选为 Codex CLI。`kiro-cli` 和 `agy` 两个外部入口的进程保护当前只支持 Windows（Kiro 宿主本身不限于 Windows）。macOS、Linux 或未安装对应客户端的用户，可在下方个人配置中为 Codex 使用 `{"codex":[{"provider":"claude-code"}]}` 保留原来的首选，或为 Kiro 使用 `{"kiro":[{"provider":"codex-cli"}]}`（可按需附加 `claude-code` 作为第二候选），否则只能完成内部评审。若其他宿主使用复制安装的旧版 `dual-review`，在 `~/.config/dual-review/config.json` 中写入 `kiro` 键前请先同步更新全部副本，否则旧版解析器会因未知宿主键拒绝整个个人配置文件。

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

每个数组包含一至两个不同产品，不能选宿主自己。禁止自定义命令、权限参数和 `auto` 模型名。配置有误时报告错误并保留内部评审。每轮固定顺序，仅第一项明确限额且清理完成时尝试第二项一次。未安装、未登录、超时、模型不可用均不会切换。`kiro-cli` 和 `agy` 的额度判据有合成测试，尚未用真实限额验证。

| provider | 配置与前置条件 |
|---|---|
| `kiro-cli` | 仅 Windows。必填 `model` 和 `effort`（low、medium、high、xhigh、max，具体以模型支持为准）。安装并登录 [Kiro CLI](https://kiro.dev/docs/cli/headless/)，用 `kiro-cli chat --list-models --format json` 查看 ID。Windows 也检查 `%LOCALAPPDATA%/Kiro-Cli/kiro-cli.exe`。本机验证版本 3.10.2。 |
| `agy` | 仅 Windows。必填 `model`，档位包含在 `agy models` 列出的完整 slug 中。安装并登录，权限模式须为 request-review 或 strict，不能有 permissions.allow 放行项。 |
| `claude-code` | 可选 `model`、`effort`。需要已登录的原生 Claude Code，使用 `claude --version`、`claude --help` 核实 safe mode、dontAsk 和空工具列表。 |
| `codex-cli` | 可选 `model`、`effort`，未指定的字段沿用 CODEX_HOME 下 config.toml 的顶层设置。安装并登录 [Codex CLI](https://learn.chatgpt.com/docs/developer-commands?surface=cli)。Windows 使用原生 codex.exe。 |
| `codex-plugin` | 仅 Claude Code，不接受模型选项。安装 OpenAI Codex 插件并运行 `/codex:setup`。可手动运行 `/codex:rescue --wait "只回答 OK，不修改文件"` 验证。 |

插件按授权范围自行读取仓库。其他入口只提供预检通过的快照，排除凭据、数据库、用户数据、生产日志和无关私有内容。`kiro-cli` 使用无工具的 V2 agent 和独立临时目录，核实模型、档位及回执后清理会话。强杀可能遗留含快照的临时目录，用 `python dual-review/scripts/run_kiro_review.py sweep --older-than 86400` 检查过期状态，与 `agy` 共用清理协议。客户端沿用本机登录环境，不能保证操作系统级隔离。详见[调用与故障处理](dual-review/SKILL.md)。

修改后运行 `python -m unittest discover -s dual-review/tests`、`python dual-review/scripts/run_claude_review.py self-test` 和 `python dual-review/scripts/run_antigravity_review.py self-test`。安装或升级客户端后用合成内容验证所选入口。Windows 已实测 `kiro-cli` 与 `agy` 外部入口，Antigravity、Kiro 宿主下的 Claude 后台进程及 Kiro 宿主端到端流程仍需对应环境验证。

#### 安装位置

Antigravity 使用工作区的 `.agents/skills/` 或全局 `~/.gemini/config/skills/`，见 [Antigravity 官方文档](https://antigravity.google/docs/skills)。

Kiro 使用工作区的 `.kiro/skills/` 或全局 `~/.kiro/skills/`（Kiro CLI 3.7.1+ 也会读取工作区 `.agents/skills/` 和全局 `~/.agents/skills/`，同名时 `.kiro/skills/` 优先）；自定义 agent 需在 `resources` 中显式配置 `skill://` 路径，见 [Kiro 官方文档](https://kiro.dev/docs/skills/)。

Claude Code、Codex 与 Kiro 的个人 skill 目录不同：Claude Code 使用 `~/.claude/skills`，Codex 使用 `$HOME/.agents/skills`，Kiro 使用 `~/.kiro/skills`（已为 Codex 链接 `~/.agents/skills/dual-review` 时，Kiro CLI 3.7.1+ 可直接复用，无需在 `~/.kiro/skills/` 重复安装一份以免同名覆盖造成版本不一致；Kiro IDE 或旧版 CLI 需链接到 `~/.kiro/skills/dual-review`）。建议只保留一份仓库，再按需把目标 skill 链接到对应宿主：

```bash
git clone https://github.com/fireshort/skills.git ~/skills-public
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s ~/skills-public/dual-review ~/.claude/skills/dual-review
ln -s ~/skills-public/dual-review ~/.agents/skills/dual-review

# 仅 Kiro IDE 或 Kiro CLI < 3.7.1 需要（仅用 Kiro CLI 3.7.1+ 时无需创建 ~/.kiro/skills/dual-review；同时使用 Kiro IDE 时请用符号链接而非复制）
mkdir -p ~/.kiro/skills
ln -s ~/skills-public/dual-review ~/.kiro/skills/dual-review
```

以上宿主都支持扫描到 skill 目录的符号链接。只使用部分宿主时，只创建对应链接即可。也可以复制文件夹，但更新仓库后要重新同步全部副本：

```bash
# Claude Code
mkdir -p ~/.claude/skills/dual-review
cp -R dual-review/. ~/.claude/skills/dual-review/

# Codex（Kiro CLI 3.7.1+ 也会读取此目录）
mkdir -p ~/.agents/skills/dual-review
cp -R dual-review/. ~/.agents/skills/dual-review/

# 仅 Kiro IDE 或 Kiro CLI < 3.7.1 需要（仅用 Kiro CLI 3.7.1+ 时无需复制创建 ~/.kiro/skills/dual-review；同时使用 Kiro IDE 时建议改用符号链接以免双份副本漂移）
mkdir -p ~/.kiro/skills/dual-review
cp -R dual-review/. ~/.kiro/skills/dual-review/
```

Windows 推荐使用无需开发者模式或管理员权限的目录联接；若选择 `SymbolicLink`，通常需要开启开发者模式或使用管理员终端：

```powershell
New-Item -ItemType Directory -Force -Path "$HOME/.claude/skills", "$HOME/.agents/skills"
New-Item -ItemType Junction -Path "$HOME/.claude/skills/dual-review" -Target "$HOME/skills-public/dual-review"
New-Item -ItemType Junction -Path "$HOME/.agents/skills/dual-review" -Target "$HOME/skills-public/dual-review"

# 仅 Kiro IDE 或 Kiro CLI < 3.7.1 需要（仅用 Kiro CLI 3.7.1+ 时无需创建 ~/.kiro/skills/dual-review；同时使用 Kiro IDE 时请用目录联接而非复制）
New-Item -ItemType Directory -Force -Path "$HOME/.kiro/skills"
New-Item -ItemType Junction -Path "$HOME/.kiro/skills/dual-review" -Target "$HOME/skills-public/dual-review"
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
