# 简体中文风格约定

通用中文标点与排版基线遵循汉化基准的 `locales/zh-CN/STYLE.md`（除故事叙述与人物对话外，句中不含逗号或顿号的单句末尾不加句号；问号、感叹号与省略号照常保留）。本页记录《XIII - Classic》项目的具体约定：

- **文本角色划分**：人物对白（`/Sentences.`、`:EndMsgMap:` 及故事菜单引语 `:XIIIMenuStory:Doc*LabText`）归为 `dialogue`；关卡简报（`:TexteDuBriefing`）与服役档案（`:XIIIMenuSkill:Doc*LabText`）归为 `story`；其余界面、提示与系统文本归为 `other`。匹配规则定义在 `tools/build.py` 的 `ROLE_PATTERNS` 中。
- **专名与术语**：统一维护在 [glossary.json](glossary.json)，通过 `python tools/check_terms.py` 检查禁用译法与译名一致性。
- **标点与混排间距**：省略号统一使用 `……`，破折号使用 `——`，引号使用中文弯引号 `“”`；中文与拉丁字母、阿拉伯数字之间保留一个半角空格。
- **引擎格式符保护**：`%s`、`%i`、`%name%` 及分行符 `|` 等控制码必须与原文严格一致；运行 `tools/check_style.py` 时会先将其替换为安全占位字符，再交由汉化基准检查器校验标点。
- **特殊短条目豁免**：不构成句子的单字符按键名等特殊条目，按稳定 ID 登记在 [style_decisions.json](style_decisions.json) 中。
