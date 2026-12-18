# 构建指南

## 工程基线概览

| 项目 | 说明 |
| --- | --- |
| 目标游戏与版本 | `XIII - Classic`（Windows，Steam App ID `1170760`） |
| 支持的输入清单 | [manifests/inputs-steam.json](manifests/inputs-steam.json)：39 个 `.int` 文本文件、3 个核心贴图包，以及 `XIII.exe`、`Engine.dll`、`Core.dll` 的字节大小与 SHA-256 |
| 语言与引擎适配 | `zh-CN`；`.int` 语法解析见 `tools/intfile.py`，双字节编码与断行点处理见 `tools/cnencoding.py` |
| 本地工具链依赖 | Python 3.10+（开发测试环境为 3.15.2）、`numpy`、`Pillow`；Visual Studio 2022 Build Tools（MSBuild，MSVC v143，`Win32 Release`） |
| 锁定的外部资源 | [deps.json](deps.json)：Mongoose Fix V1 加载器（`dinput8.dll`）、霞鹜漫黑 v1.015、霞鹜文楷 v1.530、Noto Serif SC、Noto Sans SC、Fusion Pixel Font v2026.11.10 及 Make Me a Hanzi 笔画数据，均按 SHA-256 校验锁定 |
| 构建入口 | `python tools/build.py --game "<游戏目录>"`（支持任意当前工作目录） |
| 构建产物 | `dist/XIII-Classic-CN/`（可直接覆盖的目录结构）与 `dist/payload-manifest.json`（各输出文件的大小与 SHA-256） |
| 可复现性 | 编码后的文本文件、字库包、字幕数据与 DXT 贴图均由固定输入确定性生成（尚未对两次独立编译的二进制插件做逐字节比对） |

仓库不硬编码任何本机绝对路径：游戏目录与高清包目录通过命令行参数传入；自动拉取的第三方依赖存放在被 Git 忽略的 `deps/`，本地翻译记忆与中间目录输出在同样被忽略的 `work/`。

## 构建步骤

以下命令均在仓库根目录的 PowerShell 中执行：

1. **编译 ASI 插件**（产物输出至 `mongoose/data/system/plugins/XIIIMongooseFix.asi`，不纳入版本控制）：

   ```powershell
   & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe" mongoose\XIIIMongooseFix.vcxproj -p:Configuration=Release -p:Platform=Win32
   ```

2. **生成完整汉化包**：

   ```powershell
   python tools\build.py --game "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic"
   ```

   如需基于社区高清材质包重绘并打包高清贴图，可追加 `--hd "<高清材质包目录>"`（目录内需含 `Textures/` 与 `System/`）；仅调整文本、字体或过场字幕时，可追加 `--keep-images` 直接复用 `dist/` 中上次生成的贴图以缩短构建时间。

   `tools/build.py` 按顺序执行以下阶段，任一步骤校验失败均会立即中止：

   - **`tools/deps.py`**：自动下载缺失的外部字体、加载器与笔画数据，并逐项校验 `deps.json` 中的 SHA-256。
   - **`tools/inputs.py verify`**：核对原版游戏文件指纹（若目标游戏目录已安装过本补丁，则自动读取 `XIII-CN-Backup/` 中的原版备份）。指纹不符时立即退出，不写入任何产物；调试时虽可用 `--allow-unknown-input` 强行跳过，但生成结果不在受支持范围内。
   - **合并与校验译文**：解析 `.int` 文本，按优先级合并 `locales/zh-CN/overrides.json`、本地工作记忆 `work/tm/*.json` 与仓库跟踪译文 `locales/zh-CN/strings/*.json`，逐条校验格式占位符、首尾空格、引号转义与句末标点规则，并在本地写出含原文的完整审查目录 `work/catalog/`。
   - **生成字库与映射表**：汇集正文、插件设置页（`menu.tsv`）、存档关卡名（`savenames.tsv`）与角色名（`pawnnames.tsv`）中的全部非 ASCII 字符，按“只追加不重排”原则更新 `locales/zh-CN/glyphs.json`，再调用 `tools/build_font.py` 生成 `system/XIIIChinese.u` 与 `glyphs.dat`。
   - **编码文本与编译过场字幕**：按双字节编码和隐式断行规则重写 `system/*.int`，写出插件运行时词表，并调用 `tools/build_subtitles.py` 将 `locales/zh-CN/subtitles.json` 预渲染为 `subtitles.dat`。
   - **重绘并回读校验贴图**：调用 `tools/imgpatch.py` 按 `locales/zh-CN/images.json` 重绘 29 个贴图包中的带字贴图（支持通过环境变量 `IMGPATCH_TEX` 指定仅重绘单张或部分贴图；高清图可选启用 LaMa 模型补底，配置方式见 [图片文字清单](docs/IMAGES.md#补底与图像修复模型)），写回后重新解码校验像素误差与透明通道。
   - **汇总载荷与许可证**：复制编译好的插件、加载器及各开源组件许可证文本，生成 `dist/payload-manifest.json`。

   构建成功时，终端末尾会输出类似汇总信息：

   ```text
   4691 entries, 0 untranslated, 0 problems
   1579 glyphs
   ...
   written ...\dist\XIII-Classic-CN
   ```

3. **运行风格与术语检查**：

   ```powershell
   python tools\check_style.py "<汉化基准目录>"
   python tools\check_terms.py
   ```

   也可直接对 `work\catalog\*.json` 运行汉化基准自带的 `validate_catalog.py`；由于引擎格式符会被通用校验器标记为 `zh_style_review`，本项目统一通过 `tools/check_style.py` 替换为占位字符后复核，具体规则见 [STYLE.md](locales/zh-CN/STYLE.md)。

4. **安装与卸载验证**：

   本地安装与卸载命令见 [README.md](README.md#从源码构建)，完整的预检、备份、落盘回读校验及冲突拦截逻辑记录在 `tools/install.py` 文件头注释中。

## 贴图对照预览

在本地生成原图与重绘图的左右并排对照 PNG（仅用于本地审阅，切勿提交入库）：

```powershell
python tools\imgpatch.py --preview "<游戏目录>\TexturesPC" work\preview [贴图名称过滤]
```

## 常见报错排查

| 报错现象 | 原因与处理方式 |
| --- | --- |
| `originals do not match the supported-input manifest` | 游戏文件并非受支持的 Steam 原版，或已被其他补丁修改。请先卸载其他补丁，或在 Steam 中验证游戏文件完整性 |
| `sha256 ... does not match deps.json` | 下载到的外部依赖文件与锁定指纹不一致。请勿修改哈希凑数，先排查网络劫持或上游文件变更 |
| `CONFLICT ... differs from the supported original` | `install.py` 检测到目标文件已被第三方修改，为保护现场未写入任何文件；请先还原为干净的 Steam 原版 |
| 编译插件时找不到 `MSBuild.exe` | 请安装 Visual Studio 2022 Build Tools，并在安装器中勾选 **使用 C++ 的桌面开发** 工作负载 |
