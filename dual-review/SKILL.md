---
name: dual-review
description: Claude Code、Codex、Antigravity、Kiro 的双重评审工作流。合并宿主内部意见与可配置的外部独立评审，支持 Kiro CLI、agy、Claude Code CLI、Codex CLI 和 Codex 插件。用户提出评审、review、code review、请评审、检查代码、审查，或流程要求 spec review、plan review、requesting-code-review 时使用。
---

# 双重评审工作流

先按步骤 1 固定范围，按步骤 2 识别宿主、解析候选，再并行启动内部评审与第一项外部评审。外部入口只按本轮解析结果选择，下面的入口说明不决定顺序。

### 候选与回退规则

- 取已加载的 `SKILL.md` 所在目录为 `<skill-dir>`。使用 Python 3.10+（Windows 用 CPython 3.12.4+，优先 `py -3` 再试 `python`，其他系统优先 `python3`，codex-cli 需 3.11+）。核实 `--version`，全程复用同一解释器。
- 运行 `<python-exe> "<skill-dir>/scripts/review_config.py" --host codex`，按宿主替换为 `codex`、`claude-code`、`antigravity` 或 `kiro`。默认值见 [config.default.json](config.default.json)，个人 `~/.config/dual-review/config.json` 按宿主替换整个数组。不读取项目覆盖。Python 不可用、非零退出或结果异常时只运行内部评审，不能猜默认候选。
- 仅用户本轮明确指定时覆盖。如“这次用 agy”追加 `--only agy`，优先沿用当前候选的模型，只运行该项。明确给出完整候选或模型时追加 `--override-json '<JSON 数组>'`，通过 argv 传值，不拼接 shell 命令。两参数互斥，不写回。配置不能扩大授权，未获对应服务发送授权时停止外部路。
- 保存解析输出的一或两项及各自的 `model_args`，本轮不重读、不改顺序。`provider` 选择下文唯一对应的入口。插件只能在 Claude Code 使用。禁止宿主评审自己，禁止自动更换模型或推理档位。
- 启动前记录 `git status --porcelain`、批准材料的路径与逐份 SHA-256，含安全 Git 前缀获得的 diff、获准未跟踪文件、规则、指定文档及必要的跟踪源码、配置和测试。第二项发送前再次比对状态与完整清单，从即将发送的字节重算哈希，增删或变化均停止并报告路径。插件仅能按授权范围只读检查仓库。其余均用自包含快照，两项均为快照时还须逐字节匹配包装前 prompt 的 SHA-256。
- 只启动第一项。仅第一项明确限额、失败终态和清理成功且存在第二项时，按相同范围及要求启动第二项一次。第二项不预启动、不再回退，不等待限额重置。认证、网络、安装、参数、模型、工具、超时、编码、空输出、取消、清理或回执失败都不切换。未知情况按非限额处理。限额信号未经真实验证时报告覆盖缺口。

## 核心规则

1. 两路必须评审同一目标和同一范围。
2. 两路 prompt 都必须写明「只评审、不修改文件、不调用 `dual-review`、不调用其他评审 agent」。
3. 启动第一路后立即启动第二路，不等待第一路完成；两路都到达成功或判定失败的终态后再汇总。
4. 外部 reviewer 是 `dual-review` 的组成部分。即使它读到“评审一律调用 dual-review”的规则，也只能输出本路独立意见，不得再次启动双路评审。
5. 只向外部 reviewer 提供指定文档、diff，以及核实所必需的 Git 跟踪源码、测试和配置。禁止发送 `.env`、密钥、token、数据库、用户数据、生产日志和无关私有内容。
6. reviewer 的只读边界必须按“可能只是指令级约束”处理。启动两路前统一记录 `git status` 和目标 diff，结束后重新核对；若 reviewer 产生任何修改，立即报告并将该路判为失败，不自动回退或清理修改。非 Claude Code 宿主使用 `claude-code` 外部入口时已同时禁用工具并运行在私有临时目录，无需为该路单独重复 Git 核对，但流程结束时的整体核对不能省略。
7. 任何宿主启动 Claude helper 后必须保存 `state_dir`；无论成功或失败，结果收集后都必须执行 cleanup。cleanup 未成功前不得把临时评审输出与控制状态视为已清除。

## 调用方式

Claude Code、Antigravity 和 Kiro：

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
- 内部及插件 reviewer 对照真实代码、配置、测试、样例输出和下游消费方。其余外部入口依据自包含快照核对。缺少结论所需材料时单列「上下文不足」。
- 中文输出，按 Critical / Important / Suggestion 分级；每条写清「问题 → 影响 → 建议改法」并附文件路径和行号证据。
- 若 reviewer 处于 plan mode，明确要求它不创建计划文件、不调用 `ExitPlanMode`，直接输出评审结论。
- 最后给出单一 gate 结论：可进入实现 / 需修改后再进入实现；代码评审对应为可合并 / 需修改后再合并。

设计文档另加关注点「设计合理性、风险、遗漏」；实现计划另加「可行性、遗漏、风险」。

## 步骤 2：识别宿主并启动两路

优先使用系统声明的当前宿主。系统未声明时，只根据宿主专属工具识别；工具不可用时记录对应路线的缺口。仓库名、skill 路径、终端里的可执行文件和编辑器界面都不能用于识别当前 agent 的宿主。

- Claude Code → 使用 Claude Code Agent。专属工具示例为 Claude Code 的 `Agent` / `Task`。
- Codex → 使用 Codex subagent。专属工具示例为 Codex 的 `spawn_agent` / `wait_agent`。
- Antigravity → 使用 Antigravity 内部评审。专属工具示例为 Antigravity 的 `invoke_subagent`。
- Kiro → 使用 Kiro 内部评审。专属工具示例为 Kiro 的 `invoke_sub_agent`（CLI 2.x 为 `use_subagent`）与 `disclose_context`（系统声明优先，`introspect` 等跨产品共享工具仅作辅助参考）。
- 外部评审入口不可用时，保留当前宿主判定和可运行的内部评审。
- 无法识别宿主时，只运行可确认的内部评审，按步骤 4 报告为单路评审并注明宿主未知。

### 启动内部评审

解析并固定候选后，按当前宿主规则选择内部路并与第一项外部路并行启动（除下文另有顺序规定外，内部启动后立即按 provider 启动外部路，不等内部完成；Kiro 有后台能力时与 Antigravity 无 subagent 时先在后台启动外部路；无后台能力时按宿主降级规则执行）。

**Claude 内部评审**：使用 `general-purpose`；若系统列出的可用 agent 中有专职 reviewer，则优先使用。不要靠试错探测 agent 名。

**Codex 内部评审**：使用当前 Codex 提供的 `spawn_agent` 或等价 subagent 工具启动独立 reviewer。传入完整评审目标与范围；要求只读、禁止再次调用 reviewer。保留足够的任务上下文，但不要把主 agent 的预设结论写进 prompt。若可收窄 subagent 工具或权限则必须收窄，否则适用核心规则中的评审前后 Git 核对。

**Antigravity 内部评审**：用当前宿主的 `invoke_subagent` 在后台启动独立 reviewer，继承当前 workspace，传入完整评审范围，并在支持时将工具限定为只读。启动后立即进入外部路，无需等待内部结果。只有当前宿主无可用 subagent 时，才由当前 Antigravity agent 做内部评审。此时先后台启动外部路，在读取其结果前完成并记录内部意见。

**Kiro 内部评审**：在具备后台终端（Kiro IDE 的 `control_bash_process` / `control_pwsh_process` 等）或 background job（Kiro CLI 3.9.0+ V3 会话）能力时，先在后台启动本轮外部路，再立即调用 `invoke_sub_agent`（IDE 与 CLI V3；CLI 2.x 为 `use_subagent`）启动独立内部 reviewer（无论 subagent 调用是否阻塞都能保证两路并行），传入完整评审目标与范围，要求只读、禁止调用 `dual-review` 或其他评审 agent；若当前会话已列出只读评审 custom agent，可优先使用，不要靠试错探测不存在的 agent 名。若无可用 subagent 但有后台能力，先在后台启动外部路，在读取外部结果前由当前 Kiro agent 完成并记录内部意见。若无后台能力（如 CLI < 3.9.0 或非 V3 引擎仅支持前台 shell）：本轮外部入口为 `claude-code` 时，因其 `start` 立即返回并由 detached worker 异步运行，仍应先 `start` 再执行内部路并按步骤 3 用前台短命令轮询 `status`；为同步外部 CLI（`agy`、`codex-cli`）时，先由内部路（subagent，或在同时无 subagent 时由当前 Kiro agent）完成并记录内部意见，再仅当前台超时余量足以容纳外部耗时（`agy` 须不少于 `--timeout + 180` 秒，`codex-cli` 按 builder 的 `timeout` 估算；必要时缩短 helper `--timeout` 或 `codex-cli` builder 的 `timeout`）时前台运行外部路，否则按步骤 4 降级为单路评审。Kiro 默认 subagent 继承主 agent 写入工具，除非已收窄为只读 custom agent，否则适用核心规则中的评审前后 Git 核对。

### codex-plugin（仅 Claude Code）

插件为首选时执行下述并行调用。插件排第二时只启动外部 Agent，不重复启动内部评审。

在同一条消息中并行发出两个 Agent tool call。当前 Agent tool 支持 `run_in_background` 时，两路均设为后台；不支持时，在同一条消息中并行发出两个前台调用，不先等待任一路完成：

1. **Claude 内部评审**：使用 `general-purpose`；若系统列出的可用 agent 中有专职 reviewer，则优先使用。不要靠试错探测 agent 名。
2. **Codex 外部评审**：若 `codex:codex-rescue` 出现在当前可用 agent 列表中，使用该 `subagent_type`；若不可用，仍启动内部评审，把外部路记为“未安装/不可用”，按步骤 4 降级并提示 `/codex:setup`，不要靠试调用探测。

给 `codex:codex-rescue` 的请求还必须满足：

- 带 `--wait` 路由标志，让 rescue subagent 前台等待并返回完整 stdout。`--wait` 由 Claude Code 执行层消费，不属于转交给 Codex 的任务正文。
- 当前 OpenAI Codex 插件的用户命令 `/codex:rescue` 由 `codex:codex-rescue` agent 实现；README 中的最小探测由用户手动执行。skill 运行时仍只按可用 agent 列表判定，不靠试调用探测。
- 明确「只评审、不修改任何文件，输出按 Critical / Important / Suggestion 分级」。
- 不经 Skill 工具调用 `codex:review` 或 `codex:adversarial-review`。这些入口带 `disable-model-invocation: true`，只能由用户手动触发；模型可调用入口是 `codex:codex-rescue`。

若当前 Claude Code Agent tool 支持工具 allowlist，必须收窄为只读工具；否则适用核心规则中的指令级边界与评审前后 Git 核对。

**插件限额判据**：插件 1.0.6 的 companion 在 turn 失败时把 `result.error.message` 原样写到 stdout 并以非零状态退出，而 `codex-rescue` agent 的规则是“原样返回 stdout；Bash 调用失败时什么都不返回”。所以限额时 agent 可能返回单行错误，也可能返回空。只有完整返回满足全部以下条件时，才认定为限额失败。“完整返回”指 subagent 的正文，先去掉 Claude Code 在正文后追加的宿主元数据（如 agentId、续接提示）。条件：返回正文不超过 512 UTF-8 bytes；去掉首尾空白后只有一个非空物理行；把 U+2019 撇号归一成 `'` 后，该行以 `You've hit your usage limit` 开头（Codex `UsageLimitReachedError` 的 Display 文案，含 `for {limit_name}` 变体）；没有任何评审分级或 gate。空返回、多行返回、该短语出现在行中间、其他额度类文案（工作区 credits 耗尽、spend cap 等），一律不触发。插件入口只能拿到正文，没有结构化的失败标记，因此存在残余误判：若 Codex 成功返回的最终消息恰好只有这一行，也会触发第二候选。后果仅是对同一范围多跑一次已授权的 reviewer，但报告中必须写明本路是按正文推定的限额。

### 快照入口通用要求

外部快照须包含通过预检的适用项目规则（包括 `AGENTS.md`、`CLAUDE.md`），不加入用户全局规则。按 UTF-8 计算包装前 prompt 的小写 SHA-256。首个快照 builder 对即将发送的字节自算 `expected`。发生限额时，宿主保存第一项返回的 `prompt_sha256`（Claude 取自 classify-failure 的 stdout，`codex-cli` 取自 stdout，`kiro-cli` 和 `agy` 取自 stderr 的失败 JSON）。第二个快照 builder 只能以记录值为 `expected`，独立计算当前哈希进行比较，缺失、格式错误或不同均停止。若第一项为插件，则首个快照在第二项生成，按范围指纹核对。

使用临时 builder 脚本从已批准路径读取材料、在内存中构造 prompt。工作区与暂存区 diff 必须由 builder 通过 `subprocess.run([...], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)` 直接捕获在内存中；Git argv 必须使用 `git --no-pager -c core.fsmonitor= -c core.pager=cat -c diff.external= diff --no-ext-diff --no-textconv ...` 这一固定安全前缀，禁止触发仓库可配置的 pager、fsmonitor、external diff 或 textconv。已批准的未跟踪文件用 `Path.read_bytes()` 读取并严格按 UTF-8 解码。
所有快照只用一次性 Python builder，源码、diff、完整 prompt 及 base64 不进入 argv、调用方日志或临时文件。builder 只写模板、固定 argv 与批准路径，在仓库外系统 TEMP 创建，finally 删除。每份快照上限 500,000 UTF-8 bytes，超限先删减无关上下文或分组做同范围双路评审。codex-cli 见下方专用 stdin 约定，其他三个 helper 均按下列代码调用，`entry` 为冻结的当前项，`expected` 为上述哈希。

```python
scripts = Path(skill_dir) / "scripts"
provider = entry["provider"]
helper, action = {
    "kiro-cli": ("run_kiro_review.py", "run"),
    "agy": ("run_antigravity_review.py", "run"),
    "claude-code": ("run_claude_review.py", "start"),
}[provider]
argv = [sys.executable, str(scripts / helper), action, *entry["model_args"],
        "--prompt-base64-stdin", "--expected-prompt-sha256", expected]
if provider == "claude-code":
    argv += ["--cwd", str(repo_root)]
result = subprocess.run(argv, input=base64.b64encode(prompt.encode("utf-8")),
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
sys.stdout.buffer.write(result.stdout)
sys.stderr.buffer.write(result.stderr)
sys.exit(result.returncode)
```

禁用 PowerShell 文本管道和普通 print 传输，按 UTF-8 捕获。Windows Codex restricted-token 下所有 helper 调用（含自测、sweep 和生命周期命令）从首次起均按下文最小提权，不适用此沙箱的宿主按自身审批机制运行。同步 run 与后台 start 的审批对象都是固定路径的单次 builder，不申请通用 Python 前缀。审批说明要对应实际入口、材料范围、临时会话、进程与清理风险。

Claude Code 宿主中，所有同步外部 CLI 默认超时 1800 秒，超过 Claude Code Bash 工具前台的最长超时。builder 必须用 Bash 的 `run_in_background: true` 启动，再按 10–30 秒间隔用 BashOutput 或等价工具读取输出，不得用前台 Bash 等待。helper 入口（`agy`、`kiro-cli`）的 builder 必须以二进制方式把 helper 的完整 stdout、stderr 原样转发并以 helper 的退出码退出；`codex-cli` 入口的 builder 必须遵守 `### codex-cli` 约定，只在内存中检查原始 stderr（不得原样转发含回显快照的 stderr），仅向外输出校验后的正文（或限额 JSON、脱敏摘要及 `model:`/`reasoning effort:` 两行）并保留非零退出码。宿主保存后台任务 ID，按 UTF-8 回收输出流和退出码。

Kiro 宿主中，同步外部 CLI（默认超时 1800 秒）同样遵循上述分工：helper 入口（`agy`）的 builder 以二进制方式原样转发完整 stdout、stderr 与原始退出码，不能吞掉非零退出；`codex-cli` 入口的 builder 只在内存中检查 `codex` 原始 stderr，严禁原样转发，仅向外输出经回执校验的正文（或限额 JSON、脱敏错误摘要及 `model:`/`reasoning effort:` 两行）并保留非零退出码。在 Kiro IDE 使用后台终端工具按 10–30 秒间隔读取输出，在 Kiro CLI 3.9.0+ V3 借助 background job 回收；走前台降级时同样按 UTF-8 分别回收输出流与退出码。若当前 Kiro 终端或后台工具合并了 stdout/stderr、无法保证 UTF-8 完整输出或无法可靠取得真实退出码，则不得从混合文本中猜测限额 JSON 或触发回退，一律按非限额失败降级；首次在 Kiro IDE/CLI 依赖外部路回退前，必须用合成探针（向 stdout、stderr 分别输出不同标记并以退出码 3 退出）核实三者能独立取回，未经核实前，任何输出中的限额 JSON 一律不作为回退依据（按非限额失败处理）。

### kiro-cli（仅 Windows）

使用 `run_kiro_review.py`，首次调用前执行 `sweep --older-than 86400`，与 agy 共用成对所有权协议和临时目录前缀。核实原生 kiro-cli，Windows 也检查 `%LOCALAPPDATA%/Kiro-Cli/kiro-cli.exe`。helper 在独立工作区运行 V2，重定向 KIRO_HOME、KIRO_CLI_HOME，先检查 CLI 参数、私有设置与模型列表。随机 agent 关闭工具、资源、hooks 和 MCP 继承，额外传 `--trust-tools=`。只提交批准快照，禁止信任工作区或恢复会话。正常收口删除含会话的临时目录，强杀后可能残留，按 sweep 结果报告。

额度失败也须核实私有会话、工作区、agent、模型和档位。只采信通过事件顺序、档位、终态、回执及会话模型检查的 stdout。拒绝工具事件、混合会话和截断。`kiro-cli` helper 为同步进程，以宿主后台任务等待并回收，退出码 0 后再检查分级和 gate。非零时只读 stderr 的单个 JSON，仅当位于第一候选、存在第二候选且清理成功，同时满足退出码 1、`error_kind=quota_exceeded`、`quota_limited=true` 且 `prompt_sha256` 与记录一致时才尝试第二候选一次。`kiro-cli` 仅匹配 V2 prompt 阶段 runError 的完整限额消息，真实限额格式尚未实测。安装或升级后先用合成样例冒烟。

### agy（仅 Windows）

builder 可通过 `--antigravity-bin <绝对路径>` 指定新安装但尚未进入当前 PATH 的 `agy`；helper 在 Windows 还会检查 `%LOCALAPPDATA%/agy/bin/agy.exe`。helper 会验证 `agy --help` 与 `agy models`，固定本轮解析出的 slug，在私有空目录中启用 Windows AppContainer `--sandbox` 和 `--disable-slash-commands`。启动前还会读取全局 Antigravity 设置：只接受 `request-review` / `strict`，且 `permissions.allow` 必须为空；启动后的 `init.cwd`、`permission_mode`、模型和事件类型继续严格核对。私有工作区用于本轮运行和日志，结束后删除。AGY 1.5.12 实测在 `request-review` 下仍可能写入私有工作区，`init.permission_mode` 也不证明运行时 `agentMode`。headless 会拒绝需要交互审批的工具调用，并继续本轮运行（soft-deny）。输出使用固定 `--json-schema`，要求非空 `review` 与中性枚举 `decision: pass|revise`，并同时核对 `init.json_schema`、`result.json_schema` 和只含这两个字段的 `structured_output`。自由文本 `response` 不作为评审来源：agy 1.1.21 实测会在其中注入 schema 外的内部展示字段，而 `structured_output` 才是 CLI 按 schema 解析后的权威值。主流程按当前评审类型确定性映射 decision：代码对应“可合并 / 需修改后再合并”，设计与计划对应“可进入实现 / 需修改后再进入实现”，不得让模型自由改写 Gate 语义。`checkpoint` / `finish` 仅在状态合法且没有 `tool_name`、`tool_info`、`subagent_info` 时接受；任何未知 step、真实工具/子 agent、非成功终态、schema 不一致、无效结构化输出或非 UTF-8 输出都判失败。它不会把仓库作为 Antigravity workspace，也不会复用 Claude 的 state directory。

Antigravity helper 是同步进程；用宿主的 exec session 或后台任务机制等待并按 10–30 秒间隔获取新输出，退出码 0 后再检查分级和 gate。限额回退严格按“候选与回退规则”执行：非零退出时只读 stderr 的单个 JSON，仅当 `agy` 位于第一候选、存在第二候选且清理成功，同时满足退出码 1、`error_kind=quota_exceeded`、`quota_limited=true` 且 `prompt_sha256` 与记录一致时，才尝试第二候选一次；若已处于第二候选、清理失败或为其他错误则不再回退。`agy` 仅匹配失败 result 中明确的额度错误，真实限额格式尚未实测。Windows 下先把 helper 自身加入 kill-on-close Job Object，再创建 agy；子进程在创建时原子继承 Job，消除 `Popen` 返回到事后分配 Job 之间的强杀窗口。helper 正常结束时由系统关闭句柄，宿主强杀时 Job 同时终止 agy 进程树；超时或取消仍先收口直属 `Popen`。官方 headless 契约默认不续接会话；完整 prompt、base64 和源码快照仍不得进入 argv、调用方日志或临时文件。helper 自有 `agy.log` 位于带随机 ownership 的私有 work dir：state owner 与 work marker 必须用同一 token、协议版本和规范化路径双向绑定，正常终态核对后立即删除；宿主被强杀导致 `finally` 未执行时，下次可由 `sweep` 在核实 ownership 与 helper/agy PID 创建 identity 都已终止后安全清理。

当前会话首次调用 agy 前运行 `<python-exe> "<skill-dir>/scripts/run_antigravity_review.py" sweep --older-than 86400`。它只扫描系统 TEMP 下 `dual-review-antigravity-*` state 目录，校验 owner token、协议版本、work dir 反向 marker 和进程 identity；处于 `spawning_child` 却没有原子 Job 保证的记录一律拒绝清理。`cleaned` 可记录，`refused` 必须报告，不能手工批量删除。`run` 正常失败只向 stderr 输出一个 JSON；若同时 cleanup 失败，该 JSON 的 `error_kind=cleanup_failed`，并包含 `primary_error_kind`、`state_dir`、`work_dir`，不得只解析或报告主错误。

- 安装、升级或修改 Antigravity helper 后还必须运行 `<python-exe> "<skill-dir>/scripts/run_antigravity_review.py" self-test`。该自测不调用 `agy`；交付前若本机已安装并认证 `agy`，再用无敏感内容的最小 prompt 做一次真实冒烟。真实冒烟因网络、认证或额度不可用时必须明确报告，不得用离线自测冒充。

### claude-code

先核对 `<python-exe> --version`、`claude --version` 和 `claude --help`。除确认 flag 存在，还必须确认 `dontAsk` 是 `--permission-mode` 的合法值，并且 `--tools` 帮助明确说明空字符串会禁用全部工具；helper 会用相同检查再次 fail closed。所有平台都必须解析到原生 Claude Code 二进制：Windows 只接受 `.exe`/`.com`，POSIX 只接受 ELF/Mach-O；shell、command 和 script wrapper 可能丢弃空参数，helper 会以 `unsupported_claude_launcher` 拒绝启动，不得绕过。CLI 帮助文案无法证明该契约时也必须 fail closed；helper 的 `cli_contract` 错误会附带实际 `claude --version` 供诊断，但不提供绕过开关。缺失或语义不符时按步骤 4 报告。

helper 以独立后台进程运行 `claude -p`，启用 `--safe-mode`、`--permission-mode dontAsk`、`--no-session-persistence`、`--no-chrome` 和 `--output-format text`，并用 `--tools ""` 禁用全部工具。`--cwd` 只用于记录被评审仓库；Claude 子进程实际运行在系统 TEMP 下另一个与 state directory 没有父子关系、名称随机且初始为空的私有工作目录。该目录分离能避免从当前工作目录直接看到控制文件，但不是操作系统级文件系统隔离；安全边界仍依赖 safe mode、禁用全部工具以及只向 prompt 放入已批准快照。stdout/stderr 在 cleanup 前仍保存在 state directory。helper 用首尾两个随机回执检测投递截断与首尾输出截断，并严格按 UTF-8 解码 Claude 输出；首尾非空行可使用裸回执 token、原样带 helper 发出的固定指令前缀，或仅在最外层带 Markdown 的反引号/强调符号；附加其他文本、缺少任一回执、输出解码失败或回执之间没有评审正文时该路直接失败。`result` 通过二进制 stdout 原样返回合法 UTF-8 结果，避免 Windows 文本换行转换；回执不用于防护快照自身的 prompt injection，也不能证明模型正文中间没有自行省略。

调用要求：

- base64 解码后的 prompt 不得包含敏感性预检排除的内容。命令、argv、builder 脚本和 state directory 中都不得出现完整 prompt 或 base64；若无法在不落盘的前提下完成传输，则不启动外部路线，按步骤 4 降级。
- 外部 Claude 没有任何工具，不能自行读取工作区或生成 diff。主 agent 必须把固定后的 diff、目标文件，以及核实所必需的规则、跟踪源码、测试和配置内容整理成自包含 prompt 流；内容必须经过同一轮敏感性预检。不得通过恢复任何工具来省略这一步。helper 拒绝超过 500,000 UTF-8 bytes 的 prompt；超限时应删减无关上下文或拆成多组双路评审；每组的两路仍须使用相同范围，且最终必须合并各组结论，不得依赖模型静默截断。
- 默认超时为 1800 秒；确需缩短时可在 `start` 后追加 `--timeout <秒>`。只有使用非默认可执行文件时才传 `--claude-bin <路径>`，不得借此换用权限更宽松的包装器。Windows 的 `where.exe claude` 若先列出 `.cmd` 但同时存在原生 `.exe`，允许把该 `.exe` 的绝对路径传给 `--claude-bin`；找不到任何原生二进制时才停止。
- Windows 上，helper 的私有目录由 Python `tempfile` 创建为受保护 DACL，Codex restricted-token sandbox 无法访问以宿主权限创建的目录；反过来先在沙箱内调用 `start`，又可能出现“目录已创建但无法写入 `owner.json`”的孤儿目录。因此 Windows 下的 Codex 宿主对本节的 `sweep`、`status`、`result`、`stop`、`cleanup` 和按下文要求运行的 `self-test`，必须从第一次调用起就按宿主审批机制使用只覆盖该 helper 命令的最小范围提权，所有参数保持不变，不要先在沙箱内试跑。
- 任一平台需要提权运行 `start` 时，宿主实际审批对象必须是本次一次性、固定路径的 `<python-exe> <builder.py>` 顶层命令；builder 必须建在被评审仓库之外的系统临时或会话 scratchpad 中，不得申请宽泛的 Python 前缀。该 builder 仍只能包含模板、已批准路径和固定 helper argv，只能对已批准路径执行只读读取或使用上文固定安全 argv 的 Git diff，并用 `finally` 保证无论成功失败都在同一轮删除。申请审批时必须同时说明 builder 的固定 argv 与已批准读取范围、它会派生在 sandbox 外运行的 detached worker/Claude 进程树，以及后续 `status`、`result`、`stop`、`cleanup` 仍需同样的最小提权；正常情况下 helper 在 `--timeout` 到达后开始终止进程树并需要额外时间收口，若终止或监督失败则可能继续作为 pending 遗留。restricted-token sandbox 不再是该外部路的额外安全边界；必须继续依赖 `--safe-mode`、`--tools ""`、私有工作目录和仅传入已批准快照来维持只读边界，不得改用更宽松的 Claude 权限模式。
- 所有平台的“提权”都仅指在宿主审批机制下以同一用户帐户、相同系统临时目录根在 sandbox 外运行原命令，不得使用会切换用户或临时目录根的管理员提升或 `sudo`。`start` 前审批被拒时不得回到沙箱内试跑；无论审批是否通过都必须删除已写入的 builder，外部路视为未启动，按步骤 4 明确降级为单路评审并说明双路验证未完成。`start` 成功后若任一后续 helper 命令的审批被拒，不得退回沙箱重试或拼接通用杀进程命令；按 pending 上报，列出 `start` 已返回的 `state_dir` 与 `worker_pid`，`work_dir` 和 Claude PID 若无法获批读取则明确标为未知，并说明系统临时目录下可能遗留带 helper 前缀的工作目录与评审输出，后续仅按步骤 3 的进程终态核实与用户确认规则处置。
- 当前会话首次启动 Claude helper 前，运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" sweep --older-than 86400`。sweep 只扫描系统 TEMP 下本 helper 前缀的直属目录，并复用 cleanup 的 ownership 与进程终态门禁；缺失或非法 `created_at` 的目录会被拒绝，而不是被当成近期状态跳过。`cleaned` 可直接记录，`refused` 必须报告路径与原因，不得手动批量删除。
- `start` 的成功与失败都输出 JSON。成功时读取并原样保存 `state_dir` 与 `worker_pid`，不自行推导或改写路径；早期校验失败时 `state_dir` 和 `worker_pid` 均为 `null`，按 `error_kind` 报告且无需 cleanup。helper 返回成功后，内部 subagent 与外部 Claude 进程即并行执行。
- `--safe-mode` 隔离自动加载的 skills、plugins、hooks 和 `CLAUDE.md`，避免递归触发；外部 Claude 又没有文件工具，因此主 agent 必须把评审范围内适用且通过预检的 `AGENTS.md` / `CLAUDE.md` 相关规则内容放进自包含快照。
- 外部 Claude 使用 `dontAsk` 权限模式并禁用全部工具，不进入 plan mode；system guard 和 review prompt 仍必须明确要求不创建计划、不调用 `ExitPlanMode`，直接输出评审结论。
- 非 Claude Code 宿主使用 `claude-code` 入口时不调用 Codex 插件，不给 Claude CLI 传 `--wait`，也不使用 Claude TUI 的近期日志代替完整 stdout。
- worker 启动后、读取 prompt 前先持久化 `bootstrapping` PID/identity；创建 Claude 前再写 `spawning_child`，创建后立即记录 PID/PGID，再建立 Job/watchdog。任何启动窗口缺少可核验 worker 记录时，cleanup 都必须保留 state directory 与独立工作目录。POSIX 下在读取 Claude identity 前就记录 PGID；active leader 只有 identity 与仅由该子进程继承的随机环境标记都匹配时才能触发组信号。无法核验进程组、identity 或 marker 时不得发送组信号，但 worker 仍须先安全终止自己持有且尚未回收的直属 Claude 子进程。Linux 会把 zombie 视为已退出并在组探测前回收直属 leader；只有 watchdog 监督路径在 zombie leader 的 identity 仍匹配且同组后代仍存活时，才允许不依赖已不可读的 marker 继续监督原进程组。leader 已被回收、identity 无法再验证时不得仅凭旧 PGID 发信号。watchdog 监督进程关闭超时但未确认退出时必须保留其 PID/identity，不能因引用丢失而放宽 cleanup。
- 安装、升级或修改 helper 后运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" self-test`。不得使用 `python -O` 或设置 `PYTHONOPTIMIZE`；helper 会拒绝关闭断言的运行方式。该命令不调用 Claude、不读取评审快照，只验证 base64/UTF-8、回执、规范化后的成对目录、startup grace，以及当前 POSIX 平台可用时带后代的进程组终止、leader 已回收后的 fail-closed 与 Linux zombie 识别。
- 非 Windows 平台若 Codex 沙箱阻止启动独立后台进程或写入系统临时目录，在遵守上面“同一用户、同一临时目录根”的前提下，按宿主审批机制申请最小范围提权后原样重试；Windows 下的 Codex 宿主必须遵守上面的首次调用即最小提权规则。
风险：Windows 上 helper 的 worker 只用 `CREATE_NEW_PROCESS_GROUP | DETACHED_PROCESS` 脱离父进程，没有 `CREATE_BREAKAWAY_FROM_JOB`。若 Antigravity 或 Kiro 等宿主终端把命令放进 kill-on-close Job，`start` 返回后 worker 可能随终端会话结束而被终止。这两类宿主路径尚未实测。首次依赖它之前，先在对应宿主的实际终端里用无敏感内容的合成 prompt 走完一次 `start → status → result → cleanup`，确认 `start` 返回后 worker 仍在运行；未完成该冒烟时，按“实验性”在报告中注明。`start` 后首次 `status` 即为 `unknown`、`orphaned: true` 或 worker 已退出时，按步骤 3 第 2 项核实，无法确认时按 pending 上报，不重启。若确认该终端会在命令结束时关闭 Job，则该入口在 Windows 上视为不可用，按单路降级。

### codex-cli

使用已安装并认证的本地 Codex CLI。先用 `codex --version`、`codex --help`、`codex exec --help` 和 `codex features list` 核对以下参数与 feature 名称，再通过宿主的后台终端或 exec 会话立即启动一次。Windows 只接受原生 `codex.exe`（`codex.ps1`、`.cmd` 等包装器不算）。本机有多个原生安装时（例如 npm 全局包的 vendor 目录与 Codex 桌面应用自带的 `%LOCALAPPDATA%\OpenAI\Codex\bin\<hash>\codex.exe`），逐个运行 `--version`，选版本最高的一个，并在报告中写明路径与版本：旧版 CLI 可能无法使用账户当前提供的模型（实测 0.160.0 对 `gpt-6.2-sol` 返回 `model_not_in_accessible_catalog`，0.171.0-alpha.13 正常）。只用本节的 `codex exec` 入口。

Codex CLI 沿用现有的 `CODEX_HOME`，未设置或为空时使用 `~/.codex`。Codex 自行使用该目录中的登录状态和全局规则（`AGENTS.override.md` 或 `AGENTS.md`）。builder 只读现有配置，评审输入开头明确外部 reviewer 的身份和禁止递归的规则。

保留 `--ignore-user-config` 以隔离用户配置中的 MCP server、`notify`、插件和 `shell_environment_policy`。实测（Codex CLI 0.171.0-alpha.13）仅使用 `-c mcp_servers={}` 时，用户配置的 MCP server 和 `node_repl` 等工具仍可能可用，`notify` 也能将含评审快照的对话交给其他程序。builder 只从当前 Codex 目录的 `config.toml` 取 `model` 与 `model_reasoning_effort`，用 `-m` 与 `-c model_reasoning_effort=...` 显式传入。键缺失时使用 CLI 默认值并如实报告。配置文件存在但无法解析，或这两个键的值类型错误时，按步骤 4 报告。

用一次性 Python builder 按步骤 1 在内存中构造自包含的 `prompt`，包含经过敏感性预检的 diff、目标内容及必要上下文。复用快照入口通用要求中的 Git 安全参数捕获 diff。将下面的调用接在 builder 的 prompt 构造之后，`codex_exe` 为已核实的可执行文件路径。Codex 进程从临时空目录启动。`CODEX_HOME` 为相对路径时，仅在本次子进程中转成同一目录的绝对路径。完整 prompt 经 UTF-8 二进制 stdin 传输。禁止将 prompt、diff 或快照嵌入 builder、命令参数或调用方日志，或写入临时文件。

`entry` 为冻结的候选。只对未显式指定的键沿用 Codex 全局设置。发出前校验 `expected`，限额时记录该哈希。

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
else:
    model = effort = None
model = entry.get("model", model)
effort = entry.get("effort", effort)
if model:
    model_args += ["-m", model]
if effort:
    model_args += ["-c", f"model_reasoning_effort={json.dumps(effort)}"]

import hashlib
if hashlib.sha256(prompt.encode("utf-8")).hexdigest() != expected:
    raise ValueError("review snapshot changed")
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
if quota_limited:
    print(json.dumps({"quota_limited": True, "prompt_sha256": expected}))
    raise SystemExit(1)
```

Codex 的工作目录是临时空目录。请求超过上限时，可删去无关上下文或拆成多组双路评审，每组两路仍使用同一范围。仅转发经 UTF-8 严格解码且通过回执检查的正文。CLI 可能将完整 stdin 回显到 stderr，原始 stderr 只在内存中检查，对外仅报告退出码或已识别的脱敏错误摘要；另外从 stderr 开头只提取 `model:` 与 `reasoning effort:` 两行，写进报告，说明这一路实际用的模型与推理强度。

新版 CLI 通过 code mode 的 `functions.exec` 调用嵌套工具。实测（0.160.0 与 0.171.0-alpha.13）关闭 `code_mode_host` 等开关后，`functions.exec` 返回 `code-mode host is disabled`，读取探针文件和执行 `whoami` 都失败。协作工具另用 `agents.enabled=false` 和两个 multi-agent feature 开关限制。运行时略过所有成对回执标出的区间（prompt 回显和模型最终回复），在其余 stderr 检查已知的协作事件，发现即按步骤 4 判失败。feature 或配置项不兼容时按步骤 4 报告。安装或升级 Codex CLI 后，先用无敏感内容的探针（在系统 TEMP 写一个随机内容的文件，要求模型用工具读取它并执行 `whoami`）按上面的完整参数跑一次，确认两者都失败再用于真实评审。若宿主终端要求批准，使用宿主自身的审批机制，审批失败按步骤 4 降级。正常退出后清理 builder 和临时工作目录。发生超时或用户取消时，通过本轮宿主终端会话核实 Codex 及其子进程已退出，并检查临时文件清理结果。无法确认时按 pending 报告。

**Codex CLI 限额判据**：Codex CLI 以 `--color never` 运行时，按源码（`codex-rs/exec/src/event_processor_with_human_output.rs`），turn 失败的错误以 `ERROR: <message>` 单独成行写到 stderr，并且打印在模型输出之后。prompt 回显、模型最终回复、不带回执的推理摘要和 commentary 也都写到 stderr。限额判定由上面代码片段中的 `quota_limited` 在同一 builder 进程内、对内存中的原始 stderr 完成，限额失败时 builder 对外返回 `quota_limited`、`prompt_sha256` 与脱敏摘要。“脱敏”只用于对外报告。判定条件全部满足才为限额：
   - 退出码非零，且 stdout 没有带首尾回执的评审正文。
   - 回执成对出现，删除所有成对回执区间；存在不成对的回执时直接判为非限额。
   - 剩余行中**最后一个** `ERROR:` 行，去掉首尾空白并把 U+2019 撇号归一成 `'` 后，以 `ERROR: You've hit your usage limit` 开头。推理摘要或 commentary 引用该文案、该短语出现在其他位置，或其他额度类文案（工作区 credits 耗尽、spend cap 等），一律不触发。

## 步骤 3：收集并汇总

### Claude Code 宿主

采用后台调用时，保存各 Agent 或后台 CLI 返回的 task ID，使用当前宿主提供的后台任务结果工具（如 `TaskOutput`）分别等待并读取最终输出；采用步骤 2 的前台并行 fallback 时，各 Agent 或后台 CLI 的直接返回内容就是终态输出，不需要 task ID 或 `TaskOutput`。不要用用户专用的 `codex:status` / `codex:result` 代替 Agent 结果回收。

只有成功取得两路内容（外部路以实际生效的候选为准），或已按步骤 4 判定某一路失败，才进入汇总。

### Claude helper 路径

适用于所有选择 claude-code 的宿主与顺序。用 `wait_agent` 或当前宿主的等价工具等待内部 subagent 终态。helper 的 stdout/stderr 固定为 UTF-8；任何宿主都必须按 UTF-8 捕获，不得交给 Windows 默认 GBK 解码。Codex 宿主在 Windows 上必须从首次调用起、其他平台一旦进入提权路径后，以下所有 helper 调用都继续复用步骤 2 的最小提权方式，不能在生命周期中途退回 sandbox；没有同类 sandbox 的宿主不适用这条提权要求。外部 Claude 路按以下方式取回完整结果：

1. 每 10–30 秒轮询 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" status --state-dir "<state_dir>"`。`starting`、`running` 都不是终态；`starting` 在 30 秒 startup grace 内不得 cleanup。超过 grace 后，只有三种早期退出证据允许安全清理：`worker.json` 为 `bootstrapping` 且该 worker identity 已确认退出；`worker.json` 缺失，但 `launch.json` 的 protocol version ≥ 2、已记录 worker PID/identity、`worker_record_before_child: true` 且该 identity 已确认退出；或启动失败结果带 `safe_to_cleanup: true`。前两种可按 `stale: true` 清理；launch 侧也缺少可核验 worker 身份时继续 fail closed。helper 默认在 1800 秒后自动失败并终止 Claude，不重复启动外部评审。从 `start` 发出起累计超过所用 `--timeout`（默认 1800 秒）再加 120 秒仍无终态时停止轮询，按步骤 4 报告长期 pending。
2. 状态为 `unknown` 或带 `orphaned: true` 时，按返回的 PID、权限提示和 state directory 核实 worker/Claude 子进程；若同时有 `stale_heartbeat: true`，先按正常间隔再轮询一次，连续两次才升级核实。若是权限不足，用宿主审批机制以相同参数最小提权重试；Windows 已按步骤 2 提权后仍为 `unknown` 时不再扩大提权范围或改变审批对象，但后续命令仍沿用步骤 2 的同一提权方式，继续核实并在无法确定时报告 pending。不得把它当作成功、失败或重新启动的依据。
3. 状态为 `done` 后运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" result --state-dir "<state_dir>"`，按 UTF-8 读取完整 stdout；状态为 `failed` 时也运行同一命令，读取已保存的完整或部分 stdout、stderr。Claude 输出不是 UTF-8 时，`result` 会在 stdout 给出带替换字符的诊断副本、在 stderr 标明编码错误并返回非零；不得把该副本当作成功评审。极少数回执已验证、但随后写回结果或监督收口发生异常的路径会出现 `failed` 且 `receipt_verified: true`；此时正文首尾完整，可作为带失败标记的降级材料，但不能把该路判为成功。评审成败只按 `status` 输出 JSON 的 `state` 判断；命令非零退出码只表示 helper 命令自身未完整回收结果，不能代替 `state`。`done` 同时带 `supervision_error` 时，评审正文和回执仍可用，但必须报告监督进程异常；在 cleanup 的进程终态门禁通过前不能声称监督链已完整收口。
4. 用户取消评审或主流程中止时，运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" stop --state-dir "<state_dir>"`；该命令只写入带随机 ownership token 的取消请求，由原 worker 终止自己创建的 Claude 进程树，不按外部传入的 PID 发信号。stop 返回 `unknown` 时不要据此判定成功或失败，也不要直接拼接通用杀进程命令；继续按第 1 项轮询 status，直到终态或按 pending 上报。
5. 结果收集完成后运行 `<python-exe> "<skill-dir>/scripts/run_claude_review.py" cleanup --state-dir "<state_dir>"`。cleanup 会校验随机 ownership token、系统临时目录边界、独立工作目录边界、进程创建身份和 worker/Claude/watchdog 进程组终态；正常终态会短暂等待 worker 退出，机器重启或 PID 复用不会把无关进程误判为本轮进程，通过全部门禁后同时移除 state directory 与独立工作目录。startup grace 内的 `starting`、`running`、`unknown`、`spawning_child` 或遗留子进程未结束时不得清理；超过 grace 的 `starting` 仍须按第 1 项核验三种早期退出证据，launch 侧也无法核验 worker 身份时不得清理。`stale: true` 表示已证明 worker 在创建 Claude 前退出，`incomplete: true` 表示状态目录在初始化时中断，两者都已安全清理。cleanup 被拒绝时，helper 会报告 `state_dir`、已校验的 `work_dir`（无法安全解析时为 `null`）和拒绝原因；必须向用户说明其中可能仍含评审输出或控制状态。只有用户确认且进程终态已人工核实后，才可同时手动删除这两个精确目录；不得只删除 state directory 而把独立工作目录遗留在 TEMP 中。

Claude helper 到达 `failed` 后，仅当位于首位且有第二项时在 cleanup 前运行 `classify-failure --state-dir "<state_dir>"`。分类器扫描 Claude stderr 与 worker error；stdout 不做宽泛关键词扫描，只在 `claude_exit`、回执未验证、文件不超过 512 bytes、严格 UTF-8 完整读取后恰好一个非空物理行，且该行精确符合本机已实测的 Claude Code weekly-limit + reset time/timezone 格式时认定 quota，避免把正文里讨论“rate limit”的评审误判为额度失败。其他限额文案在未经实测并加入回归前 fail closed。分类命令只有退出码 0 才产生有效分类；任何非零退出（包括 stdout JSON 写着 `reason: result_missing`）都表示分类器自身未完成，不得据其触发 fallback。只有它输出 `quota_limited: true` 且 `prompt_sha256` 是严格小写 64 位十六进制值才记录 fallback 条件；随后仍必须成功执行 cleanup。

状态字段按以下边界处理，不能把诊断字段当成成功信号：

- `failure_reason=stopped_by_caller` 表示已取消，不自动重试；`timeout` 表示超过 helper 限时；`claude_exit` 表示 Claude 非零退出，先读 stderr；`output_encoding`、`receipt_missing`、`empty_review`、`worker_error` 都表示该路失败。
- `receipt_missing` 或 `empty_review` 时，已保存 stdout 只能作为未验证的诊断材料，不能作为成功评审；`output_encoding` 的替换字符副本同理。
- `safe_to_cleanup: true` 只说明缺少 worker 记录的早期启动失败可以安全清理，不代表评审成功。
- `orphaned: true` 或 `state=unknown` 表示进程身份或生命周期仍不确定，必须按上面的 PID/权限流程核实，不能重启、清理或判定成功。

### 其他入口

分别等待内部 reviewer 和最终外部候选。插件取 Agent 直接返回或后台任务完整输出。`codex-cli` 必须退出码 0、stdout 严格 UTF-8 且首尾回执正确。`agy` 只取已校验的结构化结果，`kiro-cli` 只取 helper 校验后正文。非预期的文件变化立即报告并判该路失败。

### 通用汇总规则

任一路输出为空、缺少所要求的分级或 gate、或不含完整评审结论时，视为该路失败。

两路成功后：

1. 合并去重。同一问题严重级别不同时取更高等级。
2. 两路结论冲突时并列展示并标注来源，不擅自丢弃任何一方。
3. 按 Critical → Important → Suggestion 排序。
4. 根据合并后的最高风险给出一次总 gate 结论，不把任一路自报的“通过”直接当作最终结论。
5. 任一路单列的「上下文不足」必须原样保留在汇总中，并作为总 gate 的未覆盖风险；不得用另一路的推测静默填补。

## 步骤 4：处理失败

- 只按“候选与回退规则”和各入口的限额判据决定是否启动第二项。报告实际入口、模型与推理档位（无法核实的只报请求值）、切换原因和验证缺口。除插件专用的完整单行判据外，禁止根据模型正文、通用 429 或主观推测切换。
- `kiro-cli` 或 `agy` 失败时报告脱敏错误类型及退出码。kiro_pending 时保留目录、报告路径与进程未收口；kiro_missing 或不支持平台时提示 Codex 用户可自行配置 claude-code；agy 缺失、不支持平台（如 macOS/Linux）或权限不符时提示对应宿主用户可自行配置其他可用入口（如 Kiro 用户可配置 `codex-cli` 或 `claude-code`）。检查安装、登录、模型列表、权限和 CLI 兼容性，不得取消模型固定或放宽权限。cleanup_failed 另报 primary_error_kind、state_dir 和 work_dir，可能残留临时快照。核实进程后使用 sweep，不能手动批量删除。
- Codex 插件不可用时提示 `/codex:setup`。Codex CLI 失败时只报脱敏摘要，认证失败提示用平时环境执行 `codex login`。
- **非 Claude Code 宿主的 Claude 外部路失败**：先报告 `start` 的 `error_kind`、实际 stderr 或退出码。命令不存在时说明需安装 Claude Code；未认证时先核对当前 `claude --help` 和 `claude auth --help`，再提示其中实际存在的登录入口，不写死或猜测子命令；Python 运行时过旧、base64/UTF-8 输入无效、CLI 契约不兼容或只找到非原生 launcher 时报告支持边界并停止。`cli_contract` 还应报告 helper 附带的 Claude 版本，不能以文案漂移为由跳过 fail-closed 检查；输入无效时检查 builder 是否用 `subprocess.run(..., input=base64.b64encode(...))` 直接传入不含换行或空白的 bytes，不得改用 PowerShell 文本管道、宽松解码或绕过工具禁用检查。`start` 返回非空 `state_dir` 时，仍须按步骤 3 清理或报告 cleanup 被拒绝。
- **单路非限额失败**：可以用另一路结果收场，但必须明确降级为单路评审，并说明失败原因和未覆盖风险。
- **两路都失败**：不输出“通过”结论；报告两路错误和恢复方式。
- **一路长期 pending**：向用户报告 pending 状态，并明确该路尚未完成验证。
