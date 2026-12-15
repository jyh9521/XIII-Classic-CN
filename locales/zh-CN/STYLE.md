# 简体中文风格决定

通用规则来自汉化基准的 `locales/zh-CN/STYLE.md`（故事文本、人物对话以外，句中没有逗号和顿号的句子不加句号），这里只记录本项目的决定。

- 文本角色：对白（`/Sentences.`、`:EndMsgMap:`、故事菜单引语）为 dialogue；关卡简报 `TexteDuBriefing` 和服役记录 `XIIIMenuSkill:Doc*LabText` 为 story；其余为 other。规则写在 `tools/build.py` 的 `ROLE_PATTERNS`
- 术语和人名：`glossary.json`，用 `python tools/check_terms.py` 检查禁用译法
- 标点：省略号用“……”，破折号用“——”，引号用“”，中文与拉丁字母、数字之间留半角空格
- 引擎格式符（%s、%i、%name%、`|` 换行）原样保留；检查时由 `tools/check_style.py` 换成占位字符后交给基准检查器
- 不是句子的单字符键名按 ID 记录在 `style_decisions.json`
