# 外部评审配置实施计划

依据[技术设计](../specs/2026-12-13-dual-review-design.md)，在 `dual-review/` 下按以下顺序实施。

1. 新增 `config.default.json`、`scripts/review_config.py`，用临时个人配置验证三个宿主、临时选择、非法字段和顺序冻结。保留无个人配置时的默认值。
2. 新增 `scripts/run_kiro_review.py`，复用现有输入校验与进程管理。用合成问题检查工具边界、模型、档位、UTF-8、终态、回执与临时会话清理。修改 `scripts/run_antigravity_review.py` 和 `scripts/run_claude_review.py` 传递配置，保持原有调用兼容。
3. 更新 `SKILL.md` 和根 README，说明插件例外及 Python 依赖。验证反转顺序、明确限额、非限额失败、终态冲突、正文引用限额、清理失败及快照变化。运行 `python -m unittest discover -s dual-review/tests`、两个已有 helper 的 `self-test`，用合成内容实测 Kiro、agy，检查 `git diff --check`。缺少真实宿主或额度样例时分别记录。
