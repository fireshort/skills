# 外部评审候选配置与 Kiro

三个宿主保留内部评审入口。外部候选从技能随附的 `config.default.json` 取得，用户可在 `~/.config/dual-review/config.json` 按宿主整体替换数组，明确指定的本轮选择优先且不写回。Codex 默认依次使用 Kiro Opus 5.5 High、agy Gemini 4 Neon High。其余默认顺序不变。

## 约束

启动前由 Python 标准库解析并固定本轮顺序，拒绝重复键、未知字段、空数组、超过两项、重复产品、宿主自身及不适用的入口。仓库不提供覆盖文件。配置只选择内置入口、模型及支持的档位，不接受命令或权限参数。插件仅供 Claude Code，Codex CLI 沿用现有快照流程。插件不能指定模型。缺少候选依赖时只报告失败。

所有宿主均需 Python 解析配置，缺失时保留内部评审。Codex 插件只能按授权范围自行只读核对仓库，其余入口只接收授权快照。发送前后核对 Git 状态及材料指纹，两项都是快照入口时还比对包装前的 SHA-256。只在第一候选已确认额度耗尽、终态和清理均已核实后尝试第二项一次。未知错误、快照入口调用工具、权限不符、回执或清理失败均停止。

Claude 位于首位且存在下一项时，在 cleanup 前执行 classify-failure。Kiro、agy 在非零退出时也要检查事件顺序、终态和正文冲突，只有确定为额度错误且清理成功才向宿主返回 quota_limited 与 prompt_sha256。禁止搜索模型正文。真实限额样例缺失时标明覆盖缺口。

## 运行证据与边界

Windows 本机 `kiro-cli --version` 返回 `kiro-cli 3.10.2`，`chat --list-models --format json` 包含 `claude-opus-5.5`。`agy models` 包含 `gemini-4-neon-high`。旧 agy helper 在运行时直接传入 DEFAULT_MODEL，需要把解析结果贯穿模型检查、调用及响应核对。

合成测试以 `chat --v2 --no-interactive --model claude-opus-5.5 --effort high --trust-tools= --output-format stream-json --agent <随机名>` 运行。自定义 agent 设空 tools、resources、hooks 并关闭 MCP 继承。请求读取临时文件得到 `NO_TOOL`，事件显示 `effort=high`、`status=success`、`stopReason=end_turn`。默认会话写入用户目录，子进程同时设置 KIRO_HOME 和 KIRO_CLI_HOME 后在指定目录生成 sessions/cli 文件。参见 [Kiro 无交互模式](https://kiro.dev/docs/cli/headless/)与[自定义 agent](https://kiro.dev/docs/custom-agents/configuration-reference/)。

Kiro 使用独立临时配置和工作目录，运行前检查 CLI 与重定向，运行后核实 agent、模型、档位、事件与随机首尾回执。正常退出清除本轮临时内容。强杀可能留下含快照的会话，需报告并按所有权检查清理。客户端仍使用正常登录环境，不保证系统级隔离。Kiro 与 agy 依赖 Windows Job Object，无法确认 POSIX 宿主强杀后的进程树收口，因此其他平台在发送前拒绝这两个入口。
