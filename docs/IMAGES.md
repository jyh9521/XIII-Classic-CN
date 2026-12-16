# 图片文字清单

重绘说明在 [locales/zh-CN/images.json](../locales/zh-CN/images.json)，处理方法见 [TECHNICAL](../TECHNICAL.md#贴图)。下表的单位是“一张图”，几块贴图拼成的文件算一张。对照预览用 `tools/imgpatch.py --preview` 在本地生成，游戏内截图还没有。

## 菜单与文件（60 张图，72 个贴图）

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

## 场景贴图（逐笔重绘）

关卡包里的招牌、海报、包装、证件、门牌等，共 166 组，按原图的笔形、颜色、磨损和透视逐字重画，不套现成字体。人名按 [glossary](../locales/zh-CN/glossary.json)，游艇为“蜜蜂夫人号”，SPADS 等缩写保留。

| 包 | 组数 | 例子 |
|---|---|---|
| XIII_SSH1 | 25 | 通缉令、指示牌、储物柜 |
| XIIIMeshObjets | 19 | 档案封面、门禁卡、急救箱、酒瓶、白宫通行证、支持者名单 |
| XIIIBar | 11 | 酒吧招牌、啤酒广告 |
| XIIIPlage、XIIIToits | 18 | 海滩告示、菜单、屋顶广告牌（谢里丹竞选、汽车旅馆霓虹） |
| XIIIMeshArmes | 8 | 武器和弹药箱 |
| XIIIHual2、XIII_Hualpar | 13 | 基地标牌、隧道指示、部队徽章 |
| XIIIMenuStart（文件） | 若干 | `Doc.dossier*` 档案编号、`Doc.Acount3_*` 转账单、`Doc.passport*`、`Skill.Info`、`Skill.spadslogo` 环形字、`Doc.ficheCoroner*` 验尸单、`Continue.dossier*` 印章 |
| 其余关卡包 | 约 40 | 银行、管理局、船舱、宫殿平面图、监狱、医院、教堂、港口、缆车等 |

13 像素以下的小字（表格、标签、门牌小字）改用逐像素点阵字形，来自开源的 [Fusion Pixel Font](https://github.com/TakWolf/fusion-pixel-font)（OFL-1.1，8、10、12 像素三档），按原字的粗细加粗或倾斜。笔画重绘在这个尺寸下会糊成一团，点阵字形能保证每一笔都在。

## 拟声词（漫画字重画）

36 张透明底漫画字，按原图配色、黑描边、倾斜和大小渐变重画成中文拟声词：

| 位置 | 原文 → 中文 |
|---|---|
| 主菜单、选项、按键设置 | SLAM 砰、BAM 嘭、WOO WOO 呜呜、KSSHH 嘶嘶嘶、BAOOMM 轰隆隆、BRRRR 嗡嗡嗡嗡、BUZZZ 滋滋滋、TIP TAP 嗒嗒、BANG 砰、CRASH 哗啦、CLAP CLAP 啪啪 |
| 游戏内特效（`XIIICine/effets.*`） | BANG 砰、BLAM 嘭、BAOOMM 轰隆、BZZZ 嗡嗡嗡、PLOUF 扑通、TA/TAC 嗒、VROOMM 轰轰、VROOOSH 呼呼呼、WHOOSH 嗖嗖、AAHH 啊啊、CLING 叮、CRASH 哗啦、CRAC 咔嚓、EEE 咿、KROAA 嘎啊、KSSHHH 嘶嘶嘶、QUACK 嘎嘎、TIC-TAC 嘀嗒 |
| 惨叫字母（`XIIIMenu/SFX.*`） | A 啊、H ！（拼出“啊啊啊！”） |

## 保留原文

| 内容 | 贴图 | 原因 |
|---|---|---|
| SPADS 标志 | `XIIICamp/CStapimegalo`、各处 SPADS 字样 | 部队缩写，按术语表保留 |
| 贴花 | `XIII_SSH1/SHdecalcoM` | 纯装饰，看不出完整文字 |
| FBI 文件夹 | `Doc.dossierFBI1` | 缩写在中文里通用 |
| 视频 | `.bik` 过场里的章节标题、地点、文件、拟声词 | 不改视频，改用插件叠加中文字幕，见 `locales/zh-CN/subtitles.json` |

## 补底：图像修复模型

旧字压在有褶皱、头发等画面细节的地方时（如海滩救护旗、牙膏海报），步骤写 `"hd_method": "lama"`，高清图的补底交给 LaMa 图像修复模型（Apache-2.0）按周围画面补画；`hd_lama_grow` 把擦字范围再放宽几个像素，免得留下字边。

需要另备一个装了 onnxruntime 的 Python（3.12 可用）和模型文件：

```
py -3.12 -m venv ../lamaenv
../lamaenv/Scripts/python -m pip install onnxruntime numpy pillow
curl -L -o work/models/lama_fp32.onnx https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx
```

别的位置的 Python 用环境变量 `LAMA_PYTHON` 指定。两样缺一，这些步骤退回平滑补底。
