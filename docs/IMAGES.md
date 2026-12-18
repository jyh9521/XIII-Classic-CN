# 图片文字清单

所有带字贴图的擦除与重绘指令均定义在 [locales/zh-CN/images.json](../locales/zh-CN/images.json)（共覆盖 29 个贴图包、282 组贴图），底层编解码与回读校验流程详见 [TECHNICAL.md](../TECHNICAL.md#贴图)。

下表在统计剧情档案时以“单份完整画面”为单位（由多块子贴图拼接而成的传真或报告计为 1 张）。本地可通过 `python tools/imgpatch.py --preview` 生成原图与重绘图的左右对照预览。

## 菜单与剧情档案（60 张图，72 张贴图）

| 贴图包 | 贴图名称 | 数量 | 原始内容 | 中文重绘与字体配置 |
| --- | --- | --- | --- | --- |
| `XIIIMenu` | `Loading.00`–`Loading.35`（无 `02`） | 35 | `LOADING / FROM A / TO B` 白色漫画字 | 霞鹜漫黑白字“载入中 / 从 A / 到 B”；关卡名译为中文地名，`SPADS`、`USA`、`SSH1` 等缩写保留 |
| `XIIIMenu` | `Menu.pause3`、`Menu.pause3Noel` | 2 | `PAUSE...` | Noto Serif SC Black“暂停……” |
| `XIIIVignettes` | `alertbasesoldier`、`alertsanctuaire`、`alertspads` | 3 | `ALERT!` | 霞鹜漫黑白字配黑描边“警报！” |
| `XIIIVignettes` | `mainalarm` | 1 | `ALARM!` | 霞鹜漫黑白字配黑描边“警报！” |
| `XIIIMenuStart` | `Doc.03_lettrewhitehouse` | 1 | 白宫致斯坦德威尔将军的信件 | 霞鹜文楷等宽 |
| `XIIIMenuStart` | `Doc.06_faxKim` | 1 | 致十一号的传真及 `URGENT` 印章 | 正文用霞鹜文楷等宽，印章重绘为“紧急” |
| `XIIIMenuStart` | `Doc.07articlesimu` | 1 | 报纸文章《全美进入模拟战争状态》 | 标题用 Noto Serif SC Black，正文用霞鹜文楷等宽 |
| `XIIIMenuStart` | `Doc.lettreSpads`、`Doc.10Lettre3_Conspi`、`Doc.11lettre2_con1`、`Doc.11Lettre2_Con2`、`Doc.lettrealerte`、`Doc.ordremission`、`Doc.messcarrington` | 7 | 阴谋集团往来信件（部分带 `TOP SECRET` 印章） | 正文用霞鹜文楷等宽，印章重绘为“绝密” |
| `XIIIMenuStart` | `Doc.messagesanglant` | 1 | 史蒂夫留下的血书 | 霞鹜文楷，完整保留原图血迹纹理 |
| `XIIIMenuStart` | `Doc.invitation256` | 1 | 总统酒会请柬 | Noto Serif SC（深蓝色） |
| `XIIIMenuStart` | `Doc.FaxSanctuaire1`–`4` | 1 | 关于圣所会议的传真 | Noto Serif SC 搭配霞鹜文楷 |
| `XIIIMenuStart` | `Doc.rapportpolice1`–`4` | 1 | 纽约警察局犯罪报告 | 霞鹜文楷等宽；保留页眉编号、FBI 印章与手写签名 |
| `XIIIMenuStart` | `Doc.soutienfinancier1`–`4` | 1 | 温斯洛银行支持者名单 | 译出行业与州名；保留英文人名以便与剧情角色对照 |
| `XIIIMenuStart` | `Doc.Collinebleue1`–`4` | 1 | 蓝丘诊所手术记录单 | 译出诊所地址、手术项目与患者栏；保留诊所标志 |
| `XIIIMenuStart` | `Doc.livretmilitaire1`、`Doc.livretmilitaire2` | 2 | 军方档案 `DIED DURING MISSION` 印章与放大镜文字 | 印章重绘为“任务中阵亡”，译出放大镜内文字；保留底层表格装饰细字 |
| `XIIIMenuStart` | `Doc.traiteurzoom2` | 1 | 酒会订单放大镜内的送货地址 | Noto Serif SC |

## 关卡与道具贴图（逐笔重绘）

关卡场景与交互道具包中的招牌、海报、包装盒、证件、门牌及警报按钮等，依据汉字笔画骨架并复刻原图的笔刷粗细、色彩、做旧磨损与透视角度逐字绘制，不直接套用现成印刷字体。专名统一遵循 [glossary.json](../locales/zh-CN/glossary.json)（例如游艇译为“蜜蜂夫人号”，`SPADS` 等组织缩写原样保留）。

| 贴图包 | 覆盖组数 | 代表性内容 |
| --- | --- | --- |
| `XIII_SSH1` | 25 | 通缉令、基地指示牌、储物柜标签 |
| `XIIIMeshObjets` | 19 | 档案封面、门禁卡、急救箱、酒瓶标签、白宫通行证、支持者名单 |
| `XIIIBar` | 11 | 酒吧霓虹招牌、啤酒海报 |
| `XIIIPlage`、`XIIIToits` | 20 | 海滩告示、小屋菜单、屋顶巨幅广告牌（谢里丹竞选、汽车旅馆霓虹灯） |
| `XIIIMeshArmes` | 8 | 武器箱与弹药箱涂装文字 |
| `XIIIHual2`、`XIII_Hualpar` | 13 | 军事基地标牌、隧道方向指示、部队徽章 |
| `XIIIMenuStart`（其余档案与徽标） | 若干 | `Doc.dossier*` 档案编号、`Doc.Acount3_*` 银行转账单、`Doc.passport*` 护照、`Skill.Info`、`Skill.spadslogo` 环形字、`Doc.ficheCoroner*` 验尸单、`Continue.dossier*` 印章 |
| 其余关卡贴图包 | 约 40+ | 银行、行政楼、船舱、宫殿平面图、监狱、医院、教堂、港口、潜艇与缆车站等标牌 |

对于字高不足 `13 px` 的极小文字（如表格栏头、铭牌副标题与证件细字），笔画手绘容易粘连糊团，脚本会自动切换为开源点阵字体 **[Fusion Pixel Font](https://github.com/TakWolf/fusion-pixel-font)**（SIL OFL 1.1，含 `8 px`、`10 px`、`12 px` 三档），再按原图字重与倾角微调，确保低分辨率贴图下笔画依然清晰可辨。

## 漫画拟声词

菜单点击反馈、过场镜头与敌人头顶的透明底漫画拟声词，均按原图的渐变配色、黑色粗描边、倾斜角度与字号节奏重画为中文拟声词：

| 出现位置 | 原文与中文对照示例 |
| --- | --- |
| 主菜单、选项与按键设置 | `SLAM` 砰、`BAM` 嘭、`WOO WOO` 呜呜、`KSSHH` 嘶嘶、`BAOOMM` 轰隆隆、`BRRRR` 嗡嗡嗡嗡、`BUZZZ` 滋滋滋、`TIP TAP` 嗒嗒、`BANG` 砰、`CRASH` 哗啦、`CLAP CLAP` 啪啪 |
| 游戏内战斗与环境特效（`XIIICine/effets.*` 等） | `BANG` 砰、`BLAM` 嘭、`BAOOMM` 轰隆、`FLUMP` 噗嗵、`BZZZ` 嗡嗡、`PLOUF` 扑通、`TA / TAC` 嗒、`VROOMM` 轰、`VROOOSH` 呼呼呼、`WHOOSH` 嗖嗖嗖、`AAHH` 啊啊、`CLING` 叮、`CRASH` 哗啦、`CRAC` 咔嚓、`EEE` 咿！、`KROAA` 嘎！、`QUACK` 嘎嘎、`TIC-TAC` 嘀嗒 |
| 敌人坠落／惨叫单字（`XIIIMenu/SFX.*`） | 连续单字重绘为“啊”等，在画面中拼出渐远惨叫串 |

## 保留原文

| 类别 | 涉及资源 | 保留原因 |
| --- | --- | --- |
| 部队与机构缩写 | `XIIICamp/CStapimegalo`、`Doc.dossierFBI1` 及各处 `SPADS`、`FBI` 字样 | 专有缩写在中英文语境下通用，按术语表保留 |
| 纯装饰贴花 | `XIII_SSH1/SHdecalcoM` 等 | 仅作视觉装饰纹理，无完整可读词句 |
| 文档底层微缩字与手写签名 | 部分档案表格底纹小字、英文人名列表与签名 | 保持档案真实质感及与游戏内英文人名线索的对应关系 |
| 预渲染视频画面原字 | `.bik` 过场内的章节标题、地点字幕、特写文件与拟声词 | 不重编码原视频，改由运行时插件叠加底部对白与顶部画面注释，配置见 [subtitles.json](../locales/zh-CN/subtitles.json) |

## 补底与图像修复模型

当原图英文直接压在布料褶皱、人物发丝等高频细节之上时（如海滩救护旗、牙膏广告海报），对应的重绘配置会声明 `"hd_method": "lama"`，在高清底图上调用 **LaMa** 图像修复模型（Apache-2.0）依据周边纹理自然补齐背景，并通过 `hd_lama_grow` 外扩数个像素的掩膜边界以消除旧字残影。

如需在本地构建时启用 LaMa 补底，请单独准备一个安装有 `onnxruntime` 的 Python 环境（如 Python 3.12）及模型权重文件：

```powershell
py -3.12 -m venv ..\lamaenv
..\lamaenv\Scripts\python -m pip install onnxruntime numpy pillow
curl.exe -L -o work\models\lama_fp32.onnx https://huggingface.co/Carve/LaMa-ONNX/resolve/main/lama_fp32.onnx
```

若虚拟环境位于其他路径，可通过环境变量 `LAMA_PYTHON` 指定解释器位置。未配置该环境或缺少模型文件时，相关贴图会自动回退至常规平滑纹理补底，不会阻塞整包构建。
