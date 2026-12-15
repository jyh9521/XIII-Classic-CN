# 图片文字清单

重绘说明在 [locales/zh-CN/images.json](../locales/zh-CN/images.json)，处理方法见 [TECHNICAL](../TECHNICAL.md#贴图)。下表的单位是“一张图”，几块贴图拼成的文件算一张。对照预览用 `tools/imgpatch.py --preview` 在本地生成，游戏内截图还没有。

## 已重绘（60 张图，72 个贴图）

| 包 | 贴图 | 张数 | 原文 | 中文与字体 |
|---|---|---|---|---|
| XIIIMenu | `Loading.00`–`Loading.35`（无 02） | 35 | LOADING / FROM A / TO B，白色漫画字 | “载入中 / 从 A / 到 B”，霞鹜漫黑白字；关卡名用中文地名，SPADS、USA、SSH1 保留 |
| XIIIMenu | `Menu.pause3`、`Menu.pause3Noel` | 2 | PAUSE... | “暂停……”，Noto Serif SC Black |
| XIIIVignettes | `alertbasesoldier`、`alertsanctuaire`、`alertspads` | 3 | ALERT! | “警报！”，霞鹜漫黑白字黑描边 |
| XIIIVignettes | `mainalarm` | 1 | ALARM! | “警报！”，同上 |
| XIIIMenuStart | `Doc.03_lettrewhitehouse` | 1 | 白宫致斯坦德威尔将军的信 | 霞鹜文楷等宽 |
| XIIIMenuStart | `Doc.06_faxKim` | 1 | 给十一号的传真和 URGENT 印章 | 正文霞鹜文楷等宽，印章“紧急” |
| XIIIMenuStart | `Doc.07articlesimu` | 1 | 报纸文章《全美进入模拟战争状态》 | 标题 Noto Serif SC Black，正文霞鹜文楷等宽 |
| XIIIMenuStart | `Doc.lettreSpads`、`Doc.10Lettre3_Conspi`、`Doc.11lettre2_con1`、`Doc.11Lettre2_Con2`、`Doc.lettrealerte`、`Doc.ordremission`、`Doc.messcarrington` | 7 | 阴谋集团成员之间的信件，部分带 TOP SECRET 印章 | 霞鹜文楷等宽；印章改为“绝密” |
| XIIIMenuStart | `Doc.messagesanglant` | 1 | 史蒂夫的血书 | 霞鹜文楷，保留血迹 |
| XIIIMenuStart | `Doc.invitation256` | 1 | 总统酒会请柬 | Noto Serif SC，深蓝色 |
| XIIIMenuStart | `Doc.FaxSanctuaire1`–`4` | 1 | 关于圣所会议的传真 | Noto Serif SC 与霞鹜文楷 |
| XIIIMenuStart | `Doc.rapportpolice1`–`4` | 1 | 纽约警察局犯罪报告 | 霞鹜文楷等宽；页眉编号、FBI 印章和签名保留 |
| XIIIMenuStart | `Doc.soutienfinancier1`–`4` | 1 | 温斯洛银行支持者名单 | 行业和州名翻译，人名保留英文以便对照游戏里的人物 |
| XIIIMenuStart | `Doc.Collinebleue1`–`4` | 1 | 蓝丘诊所手术单 | 诊所地址、手术项目、患者栏翻译；诊所标志保留 |
| XIIIMenuStart | `Doc.livretmilitaire1`、`Doc.livretmilitaire2` | 2 | 军方档案的 DIED DURING MISSION 印章和放大镜里的文字 | 印章“任务中阵亡”，放大镜内文字翻译；表格底层小字保留 |
| XIIIMenuStart | `Doc.traiteurzoom2` | 1 | 酒会订单放大镜里的送货地址 | Noto Serif SC |

## 保留原文

| 内容 | 贴图 | 原因 |
|---|---|---|
| 拟声词 | `interface_home.*`、`interface_options.*`、`Controle_PC.*` 中的 BANG、CRASH、SLAM、TAP TAP 等 | 漫画风格的一部分，译文对话里也保留“TAP TAP” |
| 标志和封面 | `Doc.dossier*`（TOP SECRET、PENTAGON、WHITE HOUSE、FBI 文件夹）、`Skill.spadslogo`、XIII 标志 | 属于美术设计，文件夹里的内容已有中文界面文本 |
| 表格类证件 | `Doc.Acount3_*`（银行转账单 14 张）、`Doc.passport*`、`Skill.Info`、`Doc.ficheCoroner*`（验尸单） | 主要是姓名、编号、金额和手写字，翻译收益小，涂改风险大；暂缓 |
| 地图 | `Doc.USArougetotal1`–`2` | 只有地名缩写和标记 |
| 关卡场景贴图 | 关卡包里的招牌、海报等 | 数量多、属于场景美术，未盘点 |
| 视频 | `.bik` 过场里的章节标题、地点、文件 | 不改视频，改用插件叠加中文字幕，见 `locales/zh-CN/subtitles.json` |

“暂缓”的条目没有排除在范围外，后续可以补。关卡场景贴图还没有盘点，所以这份清单不代表全部图片文字。
