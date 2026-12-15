# 技术说明

证据等级沿用汉化基准的写法：**已验证**（有实际观察）、**高置信推断**（从代码和数据推出，未在游戏里观察）、**未验证**。

## 引擎和文本

- XIII 是 Unreal Engine 2 的 ANSI 构建，包版本 100，授权方版本 58。字符串是单字节，字体按字节索引。（已验证：解析包头和 `.int`）
- 显示文本在 `system\*.int`，Windows-1252 的 ini 文本。值有三种：整行纯文本、带引号的字符串、结构体或数组字面量，例如对话的 `Speakers=((PawnName=...,Sentences=("...")))`。有些文件把结构体整个放在引号里（`"((...))"`），解析器也按结构体处理。（已验证）
- 条目 ID 格式为 `<文件>:<段>:<键>#<序号>`，结构体里的字符串加 `/<字段>.<序号>`。同一段在文件里重复出现时序号接着数，ID 不会重复。（已验证：基准校验器不再报重复 ID）
- Core、Editor、XIIIEd、UWeb、Window、WinDrv、D3DDrv、IpDrv、Startup 这几个 `.int` 用于 Windows 对话框、日志和编辑器，不经过游戏画布，保留英文，否则会显示成乱码。（高置信推断）
- 格式符 `%s`、`%i`、`%3.1f%%`、`%name%` 和行分隔符 `|` 必须原样保留，构建时逐条比对原文和译文的格式符。

## 中文编码

每个非 ASCII 字符编码成两个字节：首字节 0x80–0xBF，次字节 0xC0–0xFF，第 i 个字形是 `0x80 + i/64`、`0xC0 + i%64`，最多 4032 个字形（首字节 0xBF 留作标记，见[断行](#断行)）（`tools/cnencoding.py`）。这两个区间不含 a–z、引号和分隔符，引擎的大小写转换、ini 解析和自动换行都不会动它们。字形表只追加不重排，所以旧版本写进存档的字符串在新版本里仍然对应同一个字。（编码设计已验证可用于主菜单显示）

字库：`tools/build_font.py` 用霞鹜漫黑把字形渲染进 1024×1024 的 DXT5 贴图，每格 64 像素，带 2 像素深色描边，打包成 `system\XIIIChinese.u`，字宽等度量写入 `system\plugins\XIIIChinese\glyphs.dat`。当前 1564 个字形，7 张贴图。

## 断行

对话气泡、任务目标和各类提示（`HudDialog`、`HudObjectifMessage`、`HudMessage`、`HudState`、`HudMPMessage`、`HudEndMessage` 的 `ProcessMessage`）不用引擎的换行，而是在脚本里按空格切词，逐词用 `StrLen` 量宽度，超宽就在词前插入 `#N`；绘制时再按 `#N` 切行。中文没有空格，整句成了一个超宽的词，结果字符串以 `#N` 开头。`DrawDlg` 只在 `#N` 位置大于 0 时才切，于是整句连同 `#N` 被画出来，后面每一行又把剩余部分整段重画一遍，文字层层重叠、溢出气泡。（已验证：反汇编 `XIII.u` 的字节码，与测试截图一致）

处理方式（`tools/cnencoding.py` 的 `with_breaks`）：

- 构建时在每个汉字后面插一个空格作为断行点，标点禁则：句读、右引号、省略号等前面不断，左引号、左括号后面不断
- 插件让紧跟在汉字后面的空格宽度为 0，也不画它，所以断行点看不见
- 译文里汉字后面本来就有的空格（如“在 B 区”）改成 `0xBF 0xC0`，插件把它画成四分之一字宽的空白，保留原来的间隔
- 首字节 0xBF 留给这类标记，字形上限因此是 4032

汉字的步进从一个行高收紧到 56/64 行高，字形居中绘制。

## 插件挂钩

中文模块在 `mongoose/source/chinese/chinese.cpp`，在 Engine.dll 里按特征码找到两个未导出的函数：

| 函数 | 特征码 | 作用 |
|---|---|---|
| CharSize | `53 55 8B 6C 24 10 8B D9 8B 4C 24 0C C7 01 00 00 00 00` | 首字节返回整个字形的宽度，次字节返回 0，引擎自己的测量和换行因此照常工作，一行不会断在两个字节中间 |
| DrawString | `83 EC 48 53 55 8B 6C 24 58 56 8D 5D 2C 57 8B CB` | 把字符串拆成 ASCII 段和中文字形，ASCII 交给原函数，中文用 `FCanvasUtil::DrawTile` 从 `XIIIChinese.u` 画出 |

每个特征码必须恰好匹配一处，否则模块关闭，日志写 `Chinese: the text path of this Engine.dll was not recognised`。挂钩只在内存里进行，不修改 `Engine.dll` 文件。

**与 Mongoose Fix 其他模块的关系。** 中文模块先挂 DrawString，之后函数开头变成跳转，HudScale 的特征码就找不到它，于是整套界面缩放被跳过，日志出现 `HudScale: the interface text path was not found`。现在中文模块记下 DrawString 的地址，HudScale 找不到特征码时改用这个地址再挂一层，缩放套在中文绘制外面。（代码已改，日志中的警告是否消失待验证）

**高 DPI。** `XIII.exe` 没有声明 DPI 感知。只要 Windows 显示缩放不是 100%，Mongoose Fix 就会按显示器真实分辨率设置窗口和后台缓冲区，Windows 再按缩放比例放大一次，画面被裁掉一部分：125% 时少五分之一，200% 时只剩左上角四分之一。插件现在在游戏创建窗口之前调用 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`（Windows 8.1 及更早的系统退回 `SetProcessDPIAware`），所有坐标都按物理像素计算，和缩放比例无关；多显示器缩放不同时也一样。插件随 WinDrv.dll 加载（它导入 dinput8.dll），游戏窗口由 WinDrv 在这之后创建，所以声明能生效。日志里的 `DPI: window ... at N percent scaling` 一行显示游戏窗口实际的感知方式和缩放比例，应为 `per-monitor aware`。（问题在 2880×1800、200% 缩放的笔记本上观察到；修复效果待验证，其他缩放比例未测试）

Mongoose Fix 设置页的标签通过 `locales/zh-CN/menu.tsv` 翻译，插件读取 `system\plugins\XIIIChinese\menu.txt`。

## 贴图

UE2 贴图对象的结构：属性（Format、USize、VSize、Palette）之后是 mip 数量（u8），每个 mip 依次为 i32 跳转偏移、压缩索引大小、数据、i32 宽、i32 高、u8 ubits/vbits。格式值：0 P8，3 DXT1，5 RGBA8，7 DXT3，8 DXT5（`tools/textures.py`）。

图片文字的处理（`tools/imgpatch.py`）：

1. 从原始 `.utx` 解码贴图；几块拼成一张图的文件（如传真、警方报告）先按网格拼好
2. 按 `locales/zh-CN/images.json` 执行操作：`fill` 填色，`erase` 去掉比纸色深的墨迹并用周围纸色补上（可设只去中性色，保留红色印章和血迹），`text` 写字（字体、字号、颜色、描边、对齐、旋转）
3. 拆回原尺寸，逐级生成 mip，用 PCA 端点的 DXT1/3/5 编码器按原格式压缩。编码后的字节数必须与原 mip 相同，然后原位覆盖包里的字节，包的大小不变
4. 写出后重新读取，每张贴图解码后与预期图像的平均误差超过 6 就报错

所以仓库只保存操作说明，不保存任何游戏像素。

## 安装

`tools/install.py` 的事务流程（预检、备份、带日志的逐文件提交、回读校验、冲突检测、卸载核对）写在脚本开头。安装状态记录在游戏目录的 `XIII-CN-Backup/install-manifest.json`，每个文件有操作类型、安装前和安装后的哈希。早期版本只留下 `added.txt`，新脚本能识别并升级这种状态。
