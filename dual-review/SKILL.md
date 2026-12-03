---
name: dual-review
description: Claude Code、Codex、Antigravity 的双重评审工作流。外部评审各有两个候选，第一候选明确限额时自动改用第二候选：Claude Code 宿主为 Codex 插件、Antigravity CLI（agy）；Codex 宿主为 Claude Code CLI、agy；Antigravity 宿主为 Codex CLI、Claude Code CLI。用户提出评审、review、code review、请评审、检查代码、审查，或流程要求进行 spec review、plan review、requesting-code-review 时使用。
---

# 双重评审工作流

先识别当前宿主，再启动内部评审，并调用另一产品完成独立外部评审。各宿主使用下表中的入口。

| 当前宿主 | 内部评审 | 第一候选外部评审 | 第二候选外部评审 |
|----------|----------|------------------|------------------|
| Claude Code | Claude Code Agent | 安装在 Claude Code 中的 Codex 插件 `codex:codex-rescue` | Antigravity CLI（`agy`）的 Gemini 4 Neon（High） |
| Codex | Codex subagent | helper 后台运行的 Claude Code CLI | `agy` 的 Gemini 4 Neon（High） |
| Antigravity | Antigravity subagent 或当前 Antigravity agent | 本地 Codex CLI 的 `codex exec` | helper 后台运行的 Claude Code CLI |

### 候选与回退规则

- 每轮外部评审先只启动第一候选。只有第一候选到达失败终态，且被确认为**明确的额度/限额失败**，并完成该候选自身的 cleanup（如有）后，才用相同的评审范围与评审要求自动启动第二候选一次。各候选的输入形式可以不同：Claude Code 插件收到自然语言请求并自行读仓库，`codex exec` 收到带回执包装的快照，Claude helper 与 `agy` helper 收到自包含快照。
- 启动第一候选前记录范围指纹：`git status --porcelain`，以及每份将要发送或被允许读取的批准材料的路径和 SHA-256。批准材料包括目标 diff（用“Codex 路径”的固定安全 Git 前缀计算）、已批准未跟踪文件、指定文档，以及核实所必需的跟踪源码、测试、配置和规则文件。第二候选的 builder 读取材料后，用即将发送的同一组字节逐项重算并比较，再用这些字节构造 prompt；任一项不同或多出未记录的文件，就不发送，按「步骤 4：处理失败」降级为单路并报告变化的路径。Codex 宿主另需满足 Claude helper 与 `agy` helper 之间的 prompt SHA-256 一致。
- 第二候选不并行预启动，不重复启动第一候选，不等待限额重置。第二候选失败时不再有第三候选，按「步骤 4：处理失败」降级为单路。Claude helper 失败后的 `classify-failure` 与回退 `agy` 只属于 Codex 宿主；Antigravity 宿主中 Claude 是第二候选，失败后不分类、不回退。
- 认证、网络、CLI 契约、编码、回执、超时、取消、空输出、安装缺失等非限额失败，都不触发第二候选。限额判据拿不准时按 fail closed 处理，不触发。
- Claude Code 宿主（Codex 插件 → `agy`）与 Antigravity 宿主（Codex CLI → Claude）这两条第二候选路径，判据依据 Codex 源码推定，尚未用真实限额输出实测，可能出现限额后也不触发的情况。不触发时按单路交付，并在报告中写明“第二候选未触发，限额判据未实测”。
- 宿主本身不能作为自己的外部候选：Claude Code 宿主不得调用 `run_claude_review.py`，Codex 宿主不使用 Codex 插件、`codex:codex-rescue` 或 `--wait`，Antigravity 宿主不调用 `run_antigravity_review.py`。这样避免把“同一产品评审自己”误报成跨产品双路评审。
- 本文所说的“Codex 插件”专指安装在 Claude Code 中的插件。

## 核心规则

1. 两路必须评审同一目标和同一范围。
2. 两路 prompt 都必须写明「只评审、不修改文件、不调用 `dual-review`、不调用其他评审 agent」。
3. 启动第一路后立即启动第二路，不等待第一路完成；两路都到达成功或判定失败的终态后再汇总。
4. 外部 reviewer 是 `dual-review` 的组成部分。即使它读到“评审一律调用 dual-review”的规则，也只能输出本路独立意见，不得再次启动双路评审。
5. 只向外部 reviewer 提供指定文档、diff，以及核实所必需的 Git 跟踪源码、测试和配置。禁止发送 `.env`、密钥、token、数据库、用户数据、生产日志和无关私有内容。
6. reviewer 的只读边界必须按“可能只是指令级约束”处理。启动两路前统一记录 `git status` 和目标 diff，结束后重新核对；若 reviewer 产生任何修改，立即报告并将该路判为失败，不自动回退或清理修改。Codex 宿主与 Antigravity 宿主的外部 Claude 已同时禁用工具并运行在私有临时目录，无需为该路单独重复 Git 核对，但流程结束时的整体核对不能省略。
7. 任何宿主启动 Claude helper 后必须保存 `state_dir`；无论成功或失败，结果收集后都必须执行 cleanup。cleanup 未成功前不得把临时评审输出与控制状态视为已清除。

## 调用方式

Claude Code 和 Antigravity：

```text
/dual-review code --uncommitted [主题名]
/dual-review code --base <分支> [主题名]
/dual-review design <文件路径> [主题名]
/dual-review plan <文件路径> [主题名]
/dual-review
```

Codex：

```text
$dual-review code --uncommitted [主题名]
$dual-review code --base <分支> [主题名]
$dual-review design <文件路径> [主题名]
$dual-review plan <文件路径> [主题名]
$dual-review
```

`spec review` 归入 `design` 类型；`plan review` 归入 `plan` 类型。

未带参数时，根据对话上下文确定类型和目标。只有无法从当前任务、工作区和 Git 状态确定具体目标时才向用户确认，禁止启动无目标的占位 reviewer。

## 步骤 1：固定评审范围

| 评审类型 | 评审范围 |
|----------|----------|
| 代码（uncommitted） | working tree diff + staged diff + 未跟踪文件 |
| 代码（branch diff） | `git diff <分支>...HEAD` |
| 设计文档 | 指定文件，并核对相关源码、配置、测试和下游消费方 |
| 实现计划 | 指定文件，并核对计划涉及的真实文件、依赖和验证入口 |

启动前读取适用的项目规则，并用 Git 状态或指定路径确认边界。两路 prompt 使用同一份范围描述；uncommitted 评审必须显式列出未跟踪文件。

固定范围前先对未跟踪文件、目标 diff 和指定文档做敏感性预检：

- 禁止项不属于用户指定目标时，从两路范围中同时排除，并只报告排除的安全路径或类别，不暴露内容。
- 禁止项本身属于用户指定目标时，不启动外部路线；内部路线可继续，但必须按单路评审报告，明确双路验证未完成。
- 不得为了维持“两路同范围”而把敏感内容发送给外部 reviewer，也不得静默让两路评审不同范围。

每路 prompt 至少包含：

- 评审目标和精确范围。
- 「你是 `dual-review` 的一条独立 reviewer。只评审，不修改任何文件；不要调用 `dual-review`、其他 skill 或其他评审 agent；不得读取或外传 `.env`、密钥、token、数据库、用户数据、生产日志和无关私有内容。」
- 对有仓库读取能力的 reviewer，要求对照真实代码、配置、测试、样例输出和下游消费方，不只检查 diff 或文档自洽性。Codex 宿主的外部 Claude 和 Antigravity 宿主的外部 Codex 都依据自包含快照，作为第二候选的 Claude helper 与 `agy` helper 也一样。快照缺少结论所必需的材料时，必须单列「上下文不足」。
- 中文输出，按 Critical / Important / Suggestion 分级；每条写清「问题 → 影响 → 建议改法」并附文件路径和行号证据。
- 若 reviewer 处于 plan mode，明确要求它不创建计划文件、不调用 `ExitPlanMode`，直接输出评审结论。
- 最后给出单一 gate 结论：可进入实现 / 需修改后再进入实现；代码评审对应为可合并 / 需修改后再合并。

设计文档另加关注点「设计合理性、风险、遗漏」；实现计划另加「可行性、遗漏、风险」。

## 步骤 2：识别宿主并启动两路

优先使用系统声明的当前宿主。系统未声明时，只根据宿主专属工具识别；工具不可用时记录对应路线的缺口。仓库名、skill 路径、终端里的可执行文件和编辑器界面都不能用于识别当前 agent 的宿主。

- Claude Code → 走 Claude Code 路径。专属工具示例为 Claude Code 的 `Agent` / `Task`。
- Codex → 走 Codex 路径。专属工具示例为 Codex 的 `spawn_agent` / `wait_agent`。
- Antigravity → 走 Antigravity 路径。专属工具示例为 Antigravity 的 `invoke_subagent`。
- 外部评审入口不可用时，保留当前宿主判定和可运行的内部评审。
- 无法识别宿主时，只运行可确认的内部评审，按步骤 4 报告为单路评审并注明宿主未知。

### Claude Code 路径

在同一条消息中并行发出两个 Agent tool call。当前 Agent tool 支持 `run_in_background` 时，两路均设为后台；不支持时，在同一条消息中并行发出两个前台调用，不先等待任一路完成：

1. **Claude 内部评审**：使用 `general-purpose`；若系统列出的可用 agent 中有专职 reviewer，则优先使用。不要靠试错探测 agent 名。
2. **Codex 外部评审**：若 `codex:codex-rescue` 出现在当前可用 agent 列表中，使用该 `subagent_type`；若不可用，仍启动内部评审，把外部路记为“未安装/不可用”，按步骤 4 降级并提示 `/codex:setup`，不要靠试调用探测。

给 `codex:codex-rescue` 的请求还必须满足：

- 带 `--wait` 路由标志，让 rescue subagent 前台等待并返回完整 stdout。`--wait` 由 Claude Code 执行层消费，不属于转交给 Codex 的任务正文。
- 当前 OpenAI Codex 插件的用户命令 `/codex:rescue` 由 `codex:codex-rescue` agent 实现；README 中的最小探测由用户手动执行。skill 运行时仍只按可用 agent 列表判定，不靠试调用探测。
- 明确「只评审、不修改任何文件，输出按 Critical / Important / Suggestion 分级」。
- 不经 Skill 工具调用 `codex:review` 或 `codex:adversarial-review`。这些入口带 `disable-model-invocation: true`，只能由用户手动触发；模型可调用入口是 `codex:codex-rescue`。

若当前 Claude Code Agent tool 支持工具 allowlist，必须收窄为只读工具；否则适用核心规则中的指令级边界与评审前后 Git 核对。

**第二候选 agy**：插件 1.0.6 的 companion 在 turn 失败时把 `result.error.message` 原样写到 stdout 并以非零状态退出，而 `codex-rescue` agent 的规则是“原样返回 stdout；Bash 调用失败时什么都不返回”。所以限额时 agent 可能返回单行错误，也可能返回空。只有完整返回满足全部以下条件时，才认定为限额失败。“完整返回”指 subagent 的正文，先去掉 Claude Code 在正文后追加的宿主元数据（如 agentId、续接提示）。条件：返回正文不超过 512 UTF-8 bytes；去掉首尾空白后只有一个非空物理行；把 U+2019 撇号归一成 `'` 后，该行以 `You've hit your usage limit` 开头（Codex `UsageLimitReachedError` 的 Display 文案，含 `for {limit_name}` 变体）；没有任何评审分级或 gate。空返回、多行返回、该短语出现在行中间、其他额度类文案（工作区 credits 耗尽、spend cap 等），一律不触发。插件入口只能拿到正文，没有结构化的失败标记，因此存在残余误判：若 Codex 成功返回的最终消息恰好只有这一行，也会触发 `agy`。后果仅是对同一范围多跑一次已授权的 reviewer，但报告中必须写明本路是按正文推定的限额。

认定限额后：

1. 按“Codex 路径”步骤 2 只确定 `<python-exe>`（不做 `claude` CLI 契约检查）。`agy` 缺失或 helper 不支持当前平台（目前仅 Windows）时，按「步骤 4：处理失败」降级。
2. 按“候选与回退规则”重新比较范围指纹，不同就不发送。
3. 用临时 builder 按“Codex 路径”的 builder 规则（内存构造、固定 Git 安全前缀、不落盘）构造自包含 prompt，把评审范围内适用且通过预检的 `AGENTS.md` / `CLAUDE.md` 规则内容一并放入（不含用户级全局规则）；自行计算 prompt UTF-8 bytes 的小写 SHA-256，再调用 `<python-exe> <skill-dir>/scripts/run_antigravity_review.py run --prompt-base64-stdin --expected-prompt-sha256 <sha256>`。Claude Code 宿主没有 `classify-failure`，这里的哈希只校验 builder 到 helper 的传输完整性。首次调用前先运行 `sweep --older-than 86400`。
4. `agy` helper 是同步进程，默认超时 1800 秒，超过 Claude Code Bash 工具前台的最长超时。builder 必须用 Bash 的 `run_in_background: true` 启动，再按 10–30 秒间隔用 BashOutput 或等价工具读取输出，不得用前台 Bash 等待。builder 必须以二进制方式把 helper 的完整 stdout、stderr 原样转发，并以 helper 的退出码退出，不能吞掉非零退出；宿主保存后台任务 ID，按 UTF-8 回收两条输出流和退出码。
5. 从“Codex 路径”只沿用与 `agy` helper 相关的内容：“Antigravity fallback 必须重建……”一段中除哈希来源外的部分、“Antigravity helper 是同步进程……”一段、“当前会话首次调用 Antigravity fallback 前……”一段，以及调用要求中的 Antigravity helper self-test 一条。Claude helper 的 builder、`claude -p` 说明和其余调用要求都不适用，Claude Code 宿主不得调用 Claude helper。

内部评审不因第二候选启动而暂停。

### Codex 路径

本节以 Codex 宿主为主。Claude helper（`run_claude_review.py`）只供 Codex 与 Antigravity 宿主使用，Claude Code 宿主不得调用；Antigravity helper（`run_antigravity_review.py`）只供 Claude Code 与 Codex 宿主使用，Antigravity 宿主不得调用。其他宿主复用本节 helper 时，把本节的“Codex 主 agent”读作当前宿主 agent。本节的提权与审批规则以 Codex restricted-token sandbox 为前提，只在当前宿主有同类 sandbox 时适用；宿主终端本就以当前用户在 sandbox 外运行时，直接执行 helper 命令，宿主要求审批时走宿主自身的审批机制。

1. **Codex 内部评审**：使用当前 Codex 提供的 `spawn_agent` 或等价 subagent 工具启动独立 reviewer。传入完整评审目标与范围；要求只读、禁止再次调用 reviewer。保留足够的任务上下文，但不要把主 agent 的预设结论写进 prompt。若可收窄 subagent 工具或权限则必须收窄，否则适用核心规则中的评审前后 Git 核对。
2. **Claude Code 外部评审**：先确定可用的 Python 解释器（Windows 仅接受 CPython 3.12.4 及以上版本，优先 `py -3`，再尝试 `python`；macOS/Linux 要求 Python 3.10 及以上版本，优先 `python3`，再尝试 `python`），将实际调用记为 `<python-exe>`；再运行 `<python-exe> --version`、`claude --version` 和 `claude --help`。除确认 flag 存在，还必须确认 `dontAsk` 是 `--permission-mode` 的合法值，并且 `--tools` 帮助明确说明空字符串会禁用全部工具；helper 会用相同检查再次 fail closed。所有平台都必须解析到原生 Claude Code 二进制：Windows 只接受 `.exe`/`.com`，POSIX 只接受 ELF/Mach-O；shell、command 和 script wrapper 可能丢弃空参数，helper 会以 `unsupported_claude_launcher` 拒绝启动，不得绕过。CLI 帮助文案无法证明该契约时也必须 fail closed；helper 的 `cli_contract` 错误会附带实际 `claude --version` 供诊断，但不提供绕过开关。缺失或语义不符时按步骤 4 报告。后续所有 helper 命令必须复用同一个 `<python-exe>`。`<skill-dir>` 取本次已加载的 `SKILL.md` 所在目录，不从当前仓库路径猜测。
3. 用临时 Python builder 在内存中构造完整 review prompt，将其 UTF-8 bytes 编码为不换行的 base64，并由 builder 通过 `subprocess.run(..., input=base64_bytes)` 直接交给对应 helper 的 stdin；任何时候都不得把完整 prompt、base64 或源码快照写入调用方临时文件。内部 reviewer 启动后立即执行 builder：

```text
<python-exe> <builder.py>
```

4. **Antigravity 第二候选（Codex 宿主）**：只有 Claude helper 已到 `failed` 终态、`classify-failure --state-dir <state_dir>` 返回 `quota_limited: true` 和本轮 `prompt_sha256`，并且上一轮 `cleanup` 成功后，才由 builder 用完全相同的 prompt bytes 自动调用 `<python-exe> <skill-dir>/scripts/run_antigravity_review.py run --prompt-base64-stdin --expected-prompt-sha256 <prompt_sha256>`。默认模型在 helper 内固定为 `gemini-4-neon-high`，不存在公开模型覆盖参数；禁止静默切换到默认路由、其他推理档位或模型。认证、网络、CLI 契约、回执、编码、超时、空输出等非限额失败不得触发 fallback。Antigravity 每轮最多尝试 1 次，失败后降级为单路并报告原因。当前 Antigravity fallback 仅支持 Windows；其他平台 fail closed，不影响 Claude 主路径。

使用临时 builder 脚本从已批准路径读取材料、在内存中构造 prompt。工作区与暂存区 diff 必须由 builder 通过 `subprocess.run([...], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)` 直接捕获在内存中；Git argv 必须使用 `git --no-pager -c core.fsmonitor= -c core.pager=cat -c diff.external= diff --no-ext-diff --no-textconv ...` 这一固定安全前缀，禁止触发仓库可配置的 pager、fsmonitor、external diff 或 textconv。已批准的未跟踪文件用 `Path.read_bytes()` 读取并严格按 UTF-8 解码。随后执行 `subprocess.run([<python-exe>, "<skill-dir>/scripts/run_claude_review.py", "start", "--cwd", <仓库根目录>, "--prompt-base64-stdin"], input=base64.b64encode(prompt.encode("utf-8")), stdout=subprocess.PIPE, stderr=subprocess.PIPE)`，再把 helper 的 stdout/stderr 以二进制转发给宿主。这样 Windows 与 POSIX 都不依赖 shell 管道。禁止 `git diff > 临时文件` 或其他源码快照落盘。builder 只能包含模板、已批准路径和固定 argv，不能嵌入源码、diff 或敏感内容，执行后立即删除；禁止用 PowerShell 字符串管道、普通 `print()` 或依赖 `$OutputEncoding` 的文本输出生成传输流。base64 必须是不插入任何空白的不换行形式；helper 会先严格校验并解码，再把原始 UTF-8 bytes 经二进制 pipe 传给 worker 与 Claude。非法 base64、非法 UTF-8、空输入、超过解码后上限的输入，以及因换行或空白导致 base64 传输尺寸超过上限，都会在启动 Claude 前 fail closed。helper 不接受 prompt 文件，也不把快照或 base64 写入 state directory。

Antigravity fallback 必须重建完全相同的 prompt bytes，并把 `classify-failure` 返回的 SHA-256 传给 helper；hash 不同就拒绝启动。字节一致要求与这一哈希来源都只适用于 Codex 宿主；Claude Code 宿主的第一候选是插件，不存在可比较的 prompt bytes，改用范围指纹与 builder 自算的哈希。builder 可通过 `--antigravity-bin <绝对路径>` 指定新安装但尚未进入当前 PATH 的 `agy`；helper 在 Windows 还会检查 `%LOCALAPPDATA%/agy/bin/agy.exe`。helper 会验证 `agy --help` 与 `agy models`，固定 Neon High slug，在私有空目录中启用 Windows AppContainer `--sandbox` 和 `--disable-slash-commands`。启动前还会读取全局 Antigravity 设置：只接受 `request-review` / `strict`，且 `permissions.allow` 必须为空；启动后的 `init.cwd`、`permission_mode`、模型和事件类型继续严格核对。私有工作区用于本轮运行和日志，结束后删除。AGY 1.5.12 实测在 `request-review` 下仍可能写入私有工作区，`init.permission_mode` 也不证明运行时 `agentMode`。headless 会拒绝需要交互审批的工具调用，并继续本轮运行（soft-deny）。输出使用固定 `--json-schema`，要求非空 `review` 与中性枚举 `decision: pass|revise`，并同时核对 `init.json_schema`、`result.json_schema` 和只含这两个字段的 `structured_output`。自由文本 `response` 不作为评审来源：agy 1.1.21 实测会在其中注入 schema 外的内部展示字段，而 `structured_output` 才是 CLI 按 schema 解析后的权威值。主流程按当前评审类型确定性映射 decision：代码对应“可合并 / 需修改后再合并”，设计与计划对应“可进入实现 / 需修改后再进入实现”，不得让模型自由改写 Gate 语义。`checkpoint` / `finish` 仅在状态合法且没有 `tool_name`、`tool_info`、`subagent_info` 时接受；任何未知 step、真实工具/子 agent、非成功终态、schema 不一致、无效结构化输出或非 UTF-8 输出都判失败。它不会把仓库作为 Antigravity workspace，也不会复用 Claude 的 state directory。

Antigravity helper 是同步进程；用宿主的 exec session 或等价机制等待，仍按 10–30 秒间隔获取新输出，不启动第二个 fallback。Windows 下先把 helper 自身加入 kill-on-close Job Object，再创建 agy；子进程在创建时原子继承 Job，消除 `Popen` 返回到事后分配 Job 之间的强杀窗口。helper 正常结束时由系统关闭句柄，宿主强杀时 Job 同时终止 agy 进程树；超时或取消仍先收口直属 `Popen`。官方 headless 契约默认不续接会话；完整 prompt、base64 和源码快照仍不得进入 argv、调用方日志或临时文件。helper 自有 `agy.log` 位于带随机 ownership 的私有 work dir：state owner 与 work marker 必须用同一 token、协议版本和规范化路径双向绑定，正常终态核对后立即删除；宿主被强杀导致 `finally` 未执行时，下次可由 `sweep` 在核实 ownership 与 helper/agy PID 创建 identity 都已终止后安全清理。

当前会话首次调用 Antigravity fallback 前运行 `<python-exe> "<skill-dir>/scripts/run_antigravity_review.py" sweep --older-than 86400`。它只扫描系统 TEMP 下 `dual-review-antigravity-*` state 目录，校验 owner token、协议版本、work dir 反向 marker 和进程 identity；处于 `spawning_child` 却没有原子 Job 保证的记录一律拒绝清理。`cleaned` 可记录，`refused` 必须报告，不能手工批量删除。`run` 正常失败只向 stderr 输出一个 JSON；若同时 cleanup 失败，该 JSON 的 `error_kind=cleanup_failed`，并包含 `primary_error_kind`、`state_dir`、`work_dir`，不得只解析或报告主错误。

helper 以独立后台进程运行 `claude -p`，启用 `--safe-mode`、`--permission-mode dontAsk`、`--no-session-persistence`、`--no-chrome` 和 `--output-format text`，并用 `--tools ""` 禁用全部工具。`--cwd` 只用于记录被评审仓库；Claude 子进程实际运行在系统 TEMP 下另一个与 state directory 没有父子关系、名称随机且初始为空的私有工作目录。该目录分离能避免从当前工作目录直接看到控制文件，但不是操作系统级文件系统隔离；安全边界仍依赖 safe mode、禁用全部工具以及只向 prompt 放入已批准快照。stdout/stderr 在 cleanup 前仍保存在 state directory。helper 用首尾两个随机回执检测投递截断与首尾输出截断，并严格按 UTF-8 解码 Claude 输出；首尾非空行可使用裸回执 token、原样带 helper 发出的固定指令前缀，或仅在最外层带 Markdown 的反引号/强调符号；附加其他文本、缺少任一回执、输出解码失败或回执之间没有评审正文时该路直接失败。`result` 通过二进制 stdout 原样返回合法 UTF-8 结果，避免 Windows 文本换行转换；回执不用于防护快照自身的 prompt injection，也不能证明模型正文中间没有自行省略。

调用要求：

- base64 解码后的 prompt 不得包含敏感性预检排除的内容。命令、argv、builder 脚本和 state directory 中都不得出现完整 prompt 或 base64；若无法在不落盘的前提下完成传输，则不启动外部路线，按步骤 4 降级。
- 外部 Claude 没有任何工具，不能自行读取工作区或生成 diff。Codex 主 agent 必须把固定后的 diff、目标文件，以及核实所必需的规则、跟踪源码、测试和配置内容整理成自包含 prompt 流；内容必须经过同一轮敏感性预检。不得通过恢复任何工具来省略这一步。helper 拒绝超过 500,000 UTF-8 bytes 的 prompt；超限时应删减无关上下文或拆成多组双路评审；每组的两路仍须使用相同范围，且最终必须合并各组结论，不得依赖模型静默截断。
- 默认超时为 1800 秒；确需缩短时可在 `start` 后追加 `--timeout <秒>`。只有使用非默认可执行文件时才传 `--claude-bin <路径>`，不得借此换用权限更宽松的包装器。Windows 的 `where.exe claude` 若先列出 `.cmd` 但同时存在原生 `.exe`，允许把该 `.exe` 的绝对路径传给 `--claude-bin`；找不到任何原生二进制时才停止。
- Windows 上，helper 的私有目录由 Python `tempfile` 创建为受保护 DACL，Codex restricted-token sandbox 无法访问以宿主权限创建的目录；反过来先在沙箱内调用 `start`，又可能出现“目录已创建但无法写入 `owner.json`”的孤儿目录。因此本节的 `sweep`、`status`、`result`、`stop`、`cleanup` 和按下文要求运行的 `self-test`，必须从第一次调用起就按宿主审批机制使用只覆盖该 helper 命令的最小范围提权，所有参数保持不变，不要先在沙箱内试跑。
- 任一平台需要提权运行 `start` 时，宿主实际审批对象必须是本次一次性、固定路径的 `<python-exe> <builder.py>` 顶层命令；builder 必须建在被评审仓库之外的系统临时或会话 scratchpad 中，不得申请宽泛的 Python 前缀。该 builder 仍只能包含模板、已批准路径和固定 helper argv，只能对已批准路径执行只读读取或使用上文固定安全 argv 的 Git diff，并用 `finally` 保证无论成功失败都在同一轮删除。申请审批时必须同时说明 builder 的固定 argv 与已批准读取范围、它会派生在 sandbox 外运行的 detached worker/Claude 进程树，以及后续 `status`、`result`、`stop`、`cleanup` 仍需同样的最小提权；正常情况下 helper 在 `--timeout` 到达后开始终止进程树并需要额外时间收口，若终止或监督失败则可能继续作为 pending 遗留。restricted-token sandbox 不再是该外部路的额外安全边界；必须继续依赖 `--safe-mode`、`--tools ""`、私有工作目录和仅传入已批准快照来维持只读边界，不得改用更宽松的 Claude 权限模式。
- 所有平台的“提权”都仅指在宿主审批机制下以同一用户帐户、相同系统临时目录根在 sandbox 外运行原命令，不得使用会切换用户或临时目录根的管理员提升或 `sudo`。`start` 前审批被拒时不得回到沙箱内试跑；无论审批是否通过都必须删除已写入的 builder，外部路视为未启动，按步骤 4 明确降级为单路评审并说明双路验证未完成。`start` 成功后若任一后续 helper 命令的审批被拒，不得退回沙箱重试或拼接通用杀进程命令；按 pending 上报，列出 `start` 已返回的 `state_dir` 与 `worker_pid`，`work_dir` 和 Claude PID 若无法获批读取则明确标为未知，并说明系统临时目录下可能遗留带 helper 前缀的工作目录与评审输出，后续仅按步骤 3 的进程终态核实与用户确认规则处置。
- 当前会话首次启动外部路前，运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" sweep --older-than 86400`。sweep 只扫描系统 TEMP 下本 helper 前缀的直属目录，并复用 cleanup 的 ownership 与进程终态门禁；缺失或非法 `created_at` 的目录会被拒绝，而不是被当成近期状态跳过。`cleaned` 可直接记录，`refused` 必须报告路径与原因，不得手动批量删除。
- `start` 的成功与失败都输出 JSON。成功时读取并原样保存 `state_dir` 与 `worker_pid`，不自行推导或改写路径；早期校验失败时 `state_dir` 和 `worker_pid` 均为 `null`，按 `error_kind` 报告且无需 cleanup。helper 返回成功后，内部 Codex subagent 与外部 Claude 进程即并行执行。
- `--safe-mode` 隔离自动加载的 skills、plugins、hooks 和 `CLAUDE.md`，避免递归触发；外部 Claude 又没有文件工具，因此 Codex 主 agent 必须把评审范围内适用且通过预检的 `AGENTS.md` / `CLAUDE.md` 相关规则内容放进自包含快照。
- 外部 Claude 使用 `dontAsk` 权限模式并禁用全部工具，不进入 plan mode；system guard 和 review prompt 仍必须明确要求不创建计划、不调用 `ExitPlanMode`，直接输出评审结论。
- Codex 路径不调用 Codex 插件，不给 Claude CLI 传 `--wait`，也不使用 Claude TUI 的近期日志代替完整 stdout。
- worker 启动后、读取 prompt 前先持久化 `bootstrapping` PID/identity；创建 Claude 前再写 `spawning_child`，创建后立即记录 PID/PGID，再建立 Job/watchdog。任何启动窗口缺少可核验 worker 记录时，cleanup 都必须保留 state directory 与独立工作目录。POSIX 下在读取 Claude identity 前就记录 PGID；active leader 只有 identity 与仅由该子进程继承的随机环境标记都匹配时才能触发组信号。无法核验进程组、identity 或 marker 时不得发送组信号，但 worker 仍须先安全终止自己持有且尚未回收的直属 Claude 子进程。Linux 会把 zombie 视为已退出并在组探测前回收直属 leader；只有 watchdog 监督路径在 zombie leader 的 identity 仍匹配且同组后代仍存活时，才允许不依赖已不可读的 marker 继续监督原进程组。leader 已被回收、identity 无法再验证时不得仅凭旧 PGID 发信号。watchdog 监督进程关闭超时但未确认退出时必须保留其 PID/identity，不能因引用丢失而放宽 cleanup。
- 安装、升级或修改 helper 后运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" self-test`。不得使用 `python -O` 或设置 `PYTHONOPTIMIZE`；helper 会拒绝关闭断言的运行方式。该命令不调用 Claude、不读取评审快照，只验证 base64/UTF-8、回执、规范化后的成对目录、startup grace，以及当前 POSIX 平台可用时带后代的进程组终止、leader 已回收后的 fail-closed 与 Linux zombie 识别。
- 安装、升级或修改 Antigravity helper 后还必须运行 `<python-exe> "<skill-dir>/scripts/run_antigravity_review.py" self-test`。该自测不调用 `agy`；交付前若本机已安装并认证 `agy`，再用无敏感内容的最小 prompt 做一次真实冒烟。真实冒烟因网络、认证或额度不可用时必须明确报告，不得用离线自测冒充。
- 非 Windows 平台若 Codex 沙箱阻止启动独立后台进程或写入系统临时目录，在遵守上面“同一用户、同一临时目录根”的前提下，按宿主审批机制申请最小范围提权后原样重试；Windows 必须遵守上面的首次调用即最小提权规则。

### Antigravity 路径

1. **Antigravity 内部评审**：用当前宿主的 `invoke_subagent` 在后台启动独立 reviewer，继承当前 workspace，传入完整评审范围，并在支持时将工具限定为只读。启动后立即进入外部路，无需等待内部结果。只有当前宿主无可用 subagent 时，才由当前 Antigravity agent 做内部评审。此时先后台启动外部路，在读取其结果前完成并记录内部意见。
2. **Codex 外部评审**：使用已安装并认证的本地 Codex CLI。先用 `codex --version`、`codex --help`、`codex exec --help` 和 `codex features list` 核对以下参数与 feature 名称，再通过宿主的后台终端或 exec 会话立即启动一次。Windows 只接受原生 `codex.exe`（`codex.ps1`、`.cmd` 等包装器不算）。本机有多个原生安装时（例如 npm 全局包的 vendor 目录与 Codex 桌面应用自带的 `%LOCALAPPDATA%\OpenAI\Codex\bin\<hash>\codex.exe`），逐个运行 `--version`，选版本最高的一个，并在报告中写明路径与版本：旧版 CLI 可能无法使用账户当前提供的模型（实测 0.160.0 对 `gpt-6.2-sol` 返回 `model_not_in_accessible_catalog`，0.171.0-alpha.13 正常）。只用本节的 `codex exec` 入口。

Codex CLI 沿用现有的 `CODEX_HOME`，未设置或为空时使用 `~/.codex`。Codex 自行使用该目录中的登录状态和全局规则（`AGENTS.override.md` 或 `AGENTS.md`）。builder 只读现有配置，评审输入开头明确外部 reviewer 的身份和禁止递归的规则。

保留 `--ignore-user-config` 以隔离用户配置中的 MCP server、`notify`、插件和 `shell_environment_policy`。实测（Codex CLI 0.171.0-alpha.13）仅使用 `-c mcp_servers={}` 时，用户配置的 MCP server 和 `node_repl` 等工具仍可能可用，`notify` 也能将含评审快照的对话交给其他程序。builder 只从当前 Codex 目录的 `config.toml` 取 `model` 与 `model_reasoning_effort`，用 `-m` 与 `-c model_reasoning_effort=...` 显式传入。键缺失时使用 CLI 默认值并如实报告。配置文件存在但无法解析，或这两个键的值类型错误时，按步骤 4 报告。

用一次性 Python builder 按步骤 1 在内存中构造自包含的 `prompt`，包含经过敏感性预检的 diff、目标内容及必要上下文。复用 Codex 路径的 Git 安全参数捕获 diff。将下面的调用接在 builder 的 prompt 构造之后，`codex_exe` 为已核实的可执行文件路径。Codex 进程从临时空目录启动。`CODEX_HOME` 为相对路径时，仅在本次子进程中转成同一目录的绝对路径。完整 prompt 经 UTF-8 二进制 stdin 传输。禁止将 prompt、diff 或快照嵌入 builder、命令参数或调用方日志，或写入临时文件。

```python
# 依赖 json、os、pathlib.Path、secrets、subprocess、tempfile、tomllib（Python 3.11+）
configured_home = os.environ.get("CODEX_HOME")
codex_home = Path(configured_home).absolute() if configured_home else Path.home() / ".codex"
child_env = None
if configured_home and not Path(configured_home).is_absolute():
    child_env = {**os.environ, "CODEX_HOME": str(codex_home)}

# 只取模型与推理强度两个键；其余用户配置由 --ignore-user-config 隔离
model_args = []
config_path = codex_home / "config.toml"
if config_path.exists():
    with config_path.open("rb") as f:
        user_config = tomllib.load(f)  # 解析失败直接抛错，fail closed
    model = user_config.get("model")
    effort = user_config.get("model_reasoning_effort")
    for key, value in (("model", model), ("model_reasoning_effort", effort)):
        if value is not None and not isinstance(value, str):
            raise RuntimeError(f"reviewer config.toml: {key} must be a string")
    if model:
        model_args += ["-m", model]
    if effort:
        model_args += ["-c", f"model_reasoning_effort={json.dumps(effort)}"]

nonce = secrets.token_hex(16)
start_receipt = f"DUAL_REVIEW_START_{nonce}"
end_receipt = f"DUAL_REVIEW_END_{nonce}"
review_input = (
    "You are the external reviewer in an existing dual-review run. "
    "Return your independent review directly. Do not invoke dual-review, "
    "tools, skills, or other reviewers. This is the external-reviewer exception "
    "to any general review workflow in your global instructions.\n"
    "Use the exact first and last receipt lines below as the first and last "
    "lines of your reply. Keep the review between them.\n"
    f"{start_receipt}\n{prompt}\n{end_receipt}\n"
).encode("utf-8")
if len(review_input) > 500_000:
    raise ValueError("Codex review input exceeds 500,000 UTF-8 bytes")

with tempfile.TemporaryDirectory(prefix="dual-review-codex-") as work_dir:
    result = subprocess.run(
        [
            codex_exe, "--no-daemon", "-a", "never", "exec",
            "--sandbox", "read-only", "--skip-git-repo-check",
            "--ignore-user-config", *model_args, "--ephemeral", "--strict-config",
            "-c", 'web_search="disabled"', "-c", "mcp_servers={}",
            "-c", "project_doc_max_bytes=0", "-c", "skills.bundled.enabled=false",
            "-c", "skills.include_instructions=false", "-c", "skills.max_context_tokens=1",
            "--enable", "skip_host_skill_discovery", "--disable", "skill_search",
            "--disable", "shell_tool", "--disable", "view_image",
            "--disable", "multi_agent", "--disable", "multi_agent_v2",
            "-c", "agents.enabled=false",
            "--disable", "hooks", "--disable", "plugins", "--disable", "apps",
            "--disable", "memories", "--disable", "browser_use",
            "--disable", "computer_use", "--disable", "image_generation",
            "--disable", "code_mode_host", "--disable", "unified_exec",
            "--disable", "goals", "--disable", "sleep_tool",
            "--color", "never", "-",
        ],
        cwd=work_dir,
        env=child_env,
        input=review_input,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=1800,
    )
stderr_lines = result.stderr.decode("utf-8", errors="replace").splitlines()
# prompt 回显和模型最终回复都带本轮回执，删除所有成对回执区间；不成对时标记，限额判定按非限额处理
kept, inside, unpaired = [], False, False
for line in stderr_lines:
    stripped = line.strip()
    if stripped == start_receipt:
        unpaired = unpaired or inside
        inside = True
    elif stripped == end_receipt:
        unpaired = unpaired or not inside
        inside = False
    elif not inside:
        kept.append(line)
unpaired = unpaired or inside
if any(line.lstrip().startswith("collab:") or "collab spawn failed:" in line
       for line in kept):
    raise RuntimeError("Codex external reviewer invoked a collaboration tool")

# 限额判定：只看剩余行中最后一个 ERROR 行。turn 失败的真实错误在模型输出之后打印，
# 不带回执的推理摘要或 commentary 即使引用该文案，也不会是最后一个 ERROR 行。
stdout_lines = [l for l in result.stdout.decode("utf-8", errors="replace").splitlines() if l.strip()]
review_ok = (len(stdout_lines) >= 3 and stdout_lines[0].strip() == start_receipt
             and stdout_lines[-1].strip() == end_receipt)
error_lines = [l.strip().replace("\u2019", "'") for l in kept if l.strip().startswith("ERROR:")]
quota_limited = (result.returncode != 0 and not review_ok and not unpaired
                 and bool(error_lines)
                 and error_lines[-1].startswith("ERROR: You've hit your usage limit"))
```

Codex 的工作目录是临时空目录。请求超过上限时，可删去无关上下文或拆成多组双路评审，每组两路仍使用同一范围。仅转发经 UTF-8 严格解码且通过回执检查的正文。CLI 可能将完整 stdin 回显到 stderr，原始 stderr 只在内存中检查，对外仅报告退出码或已识别的脱敏错误摘要；另外从 stderr 开头只提取 `model:` 与 `reasoning effort:` 两行，写进报告，说明这一路实际用的模型与推理强度。

新版 CLI 通过 code mode 的 `functions.exec` 调用嵌套工具。实测（0.160.0 与 0.171.0-alpha.13）关闭 `code_mode_host` 等开关后，`functions.exec` 返回 `code-mode host is disabled`，读取探针文件和执行 `whoami` 都失败。协作工具另用 `agents.enabled=false` 和两个 multi-agent feature 开关限制。运行时略过所有成对回执标出的区间（prompt 回显和模型最终回复），在其余 stderr 检查已知的协作事件，发现即按步骤 4 判失败。feature 或配置项不兼容时按步骤 4 报告。安装或升级 Codex CLI 后，先用无敏感内容的探针（在系统 TEMP 写一个随机内容的文件，要求模型用工具读取它并执行 `whoami`）按上面的完整参数跑一次，确认两者都失败再用于真实评审。若宿主终端要求批准，使用宿主自身的审批机制，审批失败按步骤 4 降级。正常退出后清理 builder 和临时工作目录。发生超时或用户取消时，通过本轮宿主终端会话核实 Codex 及其子进程已退出，并检查临时文件清理结果。无法确认时按 pending 报告。

3. **Claude Code 第二候选**：Codex CLI 以 `--color never` 运行时，按源码（`codex-rs/exec/src/event_processor_with_human_output.rs`），turn 失败的错误以 `ERROR: <message>` 单独成行写到 stderr，并且打印在模型输出之后。prompt 回显、模型最终回复、不带回执的推理摘要和 commentary 也都写到 stderr。限额判定由上面代码片段中的 `quota_limited` 在同一 builder 进程内、对内存中的原始 stderr 完成，builder 对外只输出 `quota_limited: true/false` 与脱敏摘要。“脱敏”只用于对外报告。判定条件全部满足才为限额：
   - 退出码非零，且 stdout 没有带首尾回执的评审正文。
   - 回执成对出现，删除所有成对回执区间；存在不成对的回执时直接判为非限额。
   - 剩余行中**最后一个** `ERROR:` 行，去掉首尾空白并把 U+2019 撇号归一成 `'` 后，以 `ERROR: You've hit your usage limit` 开头。推理摘要或 commentary 引用该文案、该短语出现在其他位置，或其他额度类文案（工作区 credits 耗尽、spend cap 等），一律不触发。

   认定后先完成 Codex 路清理（builder、临时工作目录、进程终态），按“候选与回退规则”重新比较范围指纹，再按“Codex 路径”步骤 2 的 helper 约定启动 Claude：
   - 确定 `<python-exe>`，核对 `claude` CLI 契约，首次启动前运行 `run_claude_review.py sweep --older-than 86400`。
   - builder 用与 Codex 相同的范围重新构造自包含 prompt，不含 Codex 专用的回执包装。外部 Claude 运行在 safe mode 下，不会读取任何规则文件，因此 builder 必须把评审范围内适用且通过预检的 `AGENTS.md` / `CLAUDE.md` 规则内容放入快照，与 Codex 宿主的要求相同。Codex 从 `CODEX_HOME` 自行读取的用户级全局规则不在核心规则 5 的发送范围内，不放入快照。
   - 调用 `subprocess.run([<python-exe>, "<skill-dir>/scripts/run_claude_review.py", "start", "--cwd", <仓库根目录>, "--prompt-base64-stdin"], input=base64.b64encode(prompt.encode("utf-8")), stdout=subprocess.PIPE, stderr=subprocess.PIPE)`，`--cwd` 为必填参数。
   - 按步骤 3“Codex 宿主与 Claude helper 路径”的第 1–5 项轮询、回收、`stop`、`cleanup`。跳过 `classify-failure` 和回退 `agy`，Claude 失败时直接降级为单路。

   风险：Windows 上 helper 的 worker 只用 `CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS` 脱离父进程，没有 `CREATE_BREAKAWAY_FROM_JOB`。若 Antigravity 终端把命令放进 kill-on-close Job，`start` 返回后 worker 可能随终端会话结束而被终止。这条路径尚未在 Antigravity 上实测。首次依赖它之前，先在 Antigravity 宿主的实际终端里用无敏感内容的合成 prompt 走完一次 `start → status → result → cleanup`，确认 `start` 返回后 worker 仍在运行；未完成该冒烟时，按“实验性”在报告中注明。`start` 后首次 `status` 即为 `unknown`、`orphaned: true` 或 worker 已退出时，按步骤 3 第 2 项核实，无法确认时按 pending 上报，不重启。若确认该终端会在命令结束时关闭 Job，则该入口在 Windows 上视为不可用，按单路降级。

## 步骤 3：收集并汇总

### Claude Code 宿主

采用后台调用时，保存两个 Agent 返回的 task ID，使用当前宿主提供的后台任务结果工具（如 `TaskOutput`）分别等待并读取最终输出；采用步骤 2 的前台并行 fallback 时，两个 Agent 的直接返回内容就是终态输出，不需要 task ID 或 `TaskOutput`。不要用用户专用的 `codex:status` / `codex:result` 代替 Agent 结果回收。

Codex 插件按“第二候选 agy”判据认定限额并改用 `agy` 时，外部路以 `agy` 为准：等后台 Bash 中的 builder 退出，按 UTF-8 读取 helper 的完整 stdout。成功 stdout 是 helper 从已校验的 `structured_output` 拼出的完整评审，主流程再按评审类型映射 Gate；非零退出时以 stderr 单一 JSON 的 `error_kind` 为失败原因。

只有成功取得两路内容（外部路以实际生效的候选为准），或已按步骤 4 判定某一路失败，才进入汇总。

### Codex 宿主与 Claude helper 路径

适用于 Codex 宿主的第一候选，以及 Antigravity 宿主的第二候选。用 `wait_agent` 或当前宿主的等价工具等待内部 subagent 终态。helper 的 stdout/stderr 固定为 UTF-8；任何宿主都必须按 UTF-8 捕获，不得交给 Windows 默认 GBK 解码。Codex 宿主在 Windows 上必须从首次调用起、其他平台一旦进入提权路径后，以下所有 helper 调用都继续复用步骤 2 的最小提权方式，不能在生命周期中途退回 sandbox；没有同类 sandbox 的宿主不适用这条提权要求。外部 Claude 路按以下方式取回完整结果：

1. 每 10–30 秒轮询 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" status --state-dir "<state_dir>"`。`starting`、`running` 都不是终态；`starting` 在 30 秒 startup grace 内不得 cleanup。超过 grace 后，只有三种早期退出证据允许安全清理：`worker.json` 为 `bootstrapping` 且该 worker identity 已确认退出；`worker.json` 缺失，但 `launch.json` 的 protocol version ≥ 2、已记录 worker PID/identity、`worker_record_before_child: true` 且该 identity 已确认退出；或启动失败结果带 `safe_to_cleanup: true`。前两种可按 `stale: true` 清理；launch 侧也缺少可核验 worker 身份时继续 fail closed。helper 默认在 1800 秒后自动失败并终止 Claude，不重复启动外部评审。从 `start` 发出起累计超过所用 `--timeout`（默认 1800 秒）再加 120 秒仍无终态时停止轮询，按步骤 4 报告长期 pending。
2. 状态为 `unknown` 或带 `orphaned: true` 时，按返回的 PID、权限提示和 state directory 核实 worker/Claude 子进程；若同时有 `stale_heartbeat: true`，先按正常间隔再轮询一次，连续两次才升级核实。若是权限不足，用宿主审批机制以相同参数最小提权重试；Windows 已按步骤 2 提权后仍为 `unknown` 时不再扩大提权范围或改变审批对象，但后续命令仍沿用步骤 2 的同一提权方式，继续核实并在无法确定时报告 pending。不得把它当作成功、失败或重新启动的依据。
3. 状态为 `done` 后运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" result --state-dir "<state_dir>"`，按 UTF-8 读取完整 stdout；状态为 `failed` 时也运行同一命令，读取已保存的完整或部分 stdout、stderr。Claude 输出不是 UTF-8 时，`result` 会在 stdout 给出带替换字符的诊断副本、在 stderr 标明编码错误并返回非零；不得把该副本当作成功评审。极少数回执已验证、但随后写回结果或监督收口发生异常的路径会出现 `failed` 且 `receipt_verified: true`；此时正文首尾完整，可作为带失败标记的降级材料，但不能把该路判为成功。评审成败只按 `status` 输出 JSON 的 `state` 判断；命令非零退出码只表示 helper 命令自身未完整回收结果，不能代替 `state`。`done` 同时带 `supervision_error` 时，评审正文和回执仍可用，但必须报告监督进程异常；在 cleanup 的进程终态门禁通过前不能声称监督链已完整收口。
4. 用户取消评审或主流程中止时，运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" stop --state-dir "<state_dir>"`；该命令只写入带随机 ownership token 的取消请求，由原 worker 终止自己创建的 Claude 进程树，不按外部传入的 PID 发信号。stop 返回 `unknown` 时不要据此判定成功或失败，也不要直接拼接通用杀进程命令；继续按第 1 项轮询 status，直到终态或按 pending 上报。
5. 结果收集完成后运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" cleanup --state-dir "<state_dir>"`。cleanup 会校验随机 ownership token、系统临时目录边界、独立工作目录边界、进程创建身份和 worker/Claude/watchdog 进程组终态；正常终态会短暂等待 worker 退出，机器重启或 PID 复用不会把无关进程误判为本轮进程，通过全部门禁后同时移除 state directory 与独立工作目录。startup grace 内的 `starting`、`running`、`unknown`、`spawning_child` 或遗留子进程未结束时不得清理；超过 grace 的 `starting` 仍须按第 1 项核验三种早期退出证据，launch 侧也无法核验 worker 身份时不得清理。`stale: true` 表示已证明 worker 在创建 Claude 前退出，`incomplete: true` 表示状态目录在初始化时中断，两者都已安全清理。cleanup 被拒绝时，helper 会报告 `state_dir`、已校验的 `work_dir`（无法安全解析时为 `null`）和拒绝原因；必须向用户说明其中可能仍含评审输出或控制状态。只有用户确认且进程终态已人工核实后，才可同时手动删除这两个精确目录；不得只删除 state directory 而把独立工作目录遗留在 TEMP 中。

Claude helper 到达 `failed` 后，仅 Codex 宿主需要在 cleanup 前先运行 `classify-failure --state-dir "<state_dir>"`；Antigravity 宿主跳过本段，直接 cleanup 并降级。分类器扫描 Claude stderr 与 worker error；stdout 不做宽泛关键词扫描，只在 `claude_exit`、回执未验证、文件不超过 512 bytes、严格 UTF-8 完整读取后恰好一个非空物理行，且该行精确符合本机已实测的 Claude Code weekly-limit + reset time/timezone 格式时认定 quota，避免把正文里讨论“rate limit”的评审误判为额度失败。其他限额文案在未经实测并加入回归前 fail closed。分类命令只有退出码 0 才产生有效分类；任何非零退出（包括 stdout JSON 写着 `reason: result_missing`）都表示分类器自身未完成，不得据其触发 fallback。只有它输出 `quota_limited: true` 且 `prompt_sha256` 是严格小写 64 位十六进制值才记录 fallback 条件；随后仍必须成功执行 cleanup。重新构造快照后把同一个 SHA-256 交给 Antigravity helper，hash 不同不得发送。Antigravity 成功 stdout 是 helper 从已校验 `structured_output.review` 与 `decision` 确定性拼出的完整外部评审；主流程再按当前评审类型映射最终 Gate。非零退出时 stderr 的 JSON `error_kind` 是该路失败原因，不把部分事件流、自由文本 response 或日志当作评审结果。

状态字段按以下边界处理，不能把诊断字段当成成功信号：

- `failure_reason=stopped_by_caller` 表示已取消，不自动重试；`timeout` 表示超过 helper 限时；`claude_exit` 表示 Claude 非零退出，先读 stderr；`output_encoding`、`receipt_missing`、`empty_review`、`worker_error` 都表示该路失败。
- `receipt_missing` 或 `empty_review` 时，已保存 stdout 只能作为未验证的诊断材料，不能作为成功评审；`output_encoding` 的替换字符副本同理。
- `safe_to_cleanup: true` 只说明缺少 worker 记录的早期启动失败可以安全清理，不代表评审成功。
- `orphaned: true` 或 `state=unknown` 表示进程身份或生命周期仍不确定，必须按上面的 PID/权限流程核实，不能重启、清理或判定成功。

### Antigravity 宿主

同时跟踪 Antigravity 内部 reviewer 与 Codex CLI 会话。若由当前 Antigravity agent 完成内部评审，先记录内部意见，再读取外部结果。等待 Codex 退出后，要求退出码为 0、stdout 为合法 UTF-8、首尾非空行精确匹配本轮回执，且回执之间有完整分级与 gate。去掉回执后再汇总正文。超时、取消、非零退出、编码错误或回执缺失均按步骤 4 报告；其中仅明确限额失败会改用 Claude Code CLI，之后按“Codex 宿主与 Claude helper 路径”回收。

### 通用汇总规则

任一路输出为空、缺少所要求的分级或 gate、或不含完整评审结论时，视为该路失败。

两路成功后：

1. 合并去重。同一问题严重级别不同时取更高等级。
2. 两路结论冲突时并列展示并标注来源，不擅自丢弃任何一方。
3. 按 Critical → Important → Suggestion 排序。
4. 根据合并后的最高风险给出一次总 gate 结论，不把任一路自报的“通过”直接当作最终结论。
5. 任一路单列的「上下文不足」必须原样保留在汇总中，并作为总 gate 的未覆盖风险；不得用另一路的推测静默填补。

## 步骤 4：处理失败

- **Claude 限额失败**：仅 Codex 宿主在此回退 `agy`；Antigravity 宿主中 Claude 是第二候选，其限额失败与其他失败一样直接降级为单路。Codex 宿主以 helper 的 `classify-failure` 为唯一自动 fallback 判据，不靠主 agent 自由解释错误文本。分类为限额且 cleanup 成功后，不等待 Claude 重置、不重跑 Claude，自动调用 Antigravity 的 Gemini 4 Neon（High）一次。分类不是限额、分类命令失败或 cleanup 未完成时不得调用 Antigravity。
- **Codex 限额失败（第一候选）**：判据见 Claude Code 路径的“第二候选 agy”和 Antigravity 路径第 3 项，只接受行首固定文案，不靠主 agent 自由解释错误文本。其他失败不触发第二候选。
- **第二候选失败**：Claude Code 宿主的 `agy` 按下一条处理。Antigravity 宿主的 Claude 失败时，报告 `error_kind`、`failure_reason`、stderr 和退出码，按步骤 3 第 5 项 cleanup，被拒绝时报告精确目录，不手动删除。两种情况都降级为单路，说明双路验证未完成。
- **Antigravity 回退失败（Claude Code 与 Codex 宿主）**：禁止自动改用其他模型、推理档位或 provider。报告单一错误 JSON 的 `error_kind`、实际 stderr/退出码；`cleanup_failed` 还必须报告 `primary_error_kind` 与精确 state/work dir，并在确认进程终态后交给 `sweep`，不得直接删除。`antigravity_missing` 时给出安装或 PATH 恢复方式，认证失败时提示先交互登录，模型不可用时报告固定 slug，不得删掉模型固定或放宽工具边界。该路评审未完成，不算已完成验证。
- **Claude Code 宿主的 Codex 外部路失败**：明确限额时改用 `agy`；其他失败中，若提示插件未安装或未认证，提示用户运行 `/codex:setup`。
- **Antigravity 宿主的 Codex 外部路失败**：报告具体阻塞，例如终端不可用、CLI 未安装、参数不兼容、配置解析失败、认证失败、超时或非零退出。诊断使用脱敏错误摘要。认证失败时提示用户用平时的 Codex 环境执行 `codex login`。除明确限额改用 Claude 外，保留内部评审，按单路交付。
- **Codex 宿主与 Antigravity 宿主的 Claude 外部路失败**：先报告 `start` 的 `error_kind`、实际 stderr 或退出码。命令不存在时说明需安装 Claude Code；未认证时先核对当前 `claude --help` 和 `claude auth --help`，再提示其中实际存在的登录入口，不写死或猜测子命令；Python 运行时过旧、base64/UTF-8 输入无效、CLI 契约不兼容或只找到非原生 launcher 时报告支持边界并停止。`cli_contract` 还应报告 helper 附带的 Claude 版本，不能以文案漂移为由跳过 fail-closed 检查；输入无效时检查 builder 是否用 `subprocess.run(..., input=base64.b64encode(...))` 直接传入不含换行或空白的 bytes，不得改用 PowerShell 文本管道、宽松解码或绕过工具禁用检查。`start` 返回非空 `state_dir` 时，仍须按步骤 3 清理或报告 cleanup 被拒绝。
- **单路非限额失败**：可以用另一路结果收场，但必须明确降级为单路评审，并说明失败原因和未覆盖风险。
- **两路都失败**：不输出“通过”结论；报告两路错误和恢复方式。
- **一路长期 pending**：向用户报告 pending 状态，并明确该路尚未完成验证。
