# 构建

## 项目记录

| 项目 | 值 |
|---|---|
| 游戏/平台/版本 | XIII - Classic，Windows，Steam app 1170760 |
| 支持的输入 | [manifests/inputs-steam.json](manifests/inputs-steam.json)：39 个 `.int`、3 个贴图包、`XIII.exe`/`Engine.dll`/`Core.dll` 的大小和 SHA-256 |
| 语言与适配器 | zh-CN；`.int` 解析见 `tools/intfile.py`，双字节编码见 `tools/cnencoding.py` |
| 依赖 | Python 3.10+（开发时用 3.15.2），numpy 2.5.5，Pillow 13.0.0；Visual Studio 2022 Build Tools（MSBuild，v143，Win32 Release） |
| 第三方输入 | [deps.json](deps.json)：Mongoose Fix V1 加载器、霞鹜漫黑 v1.015、霞鹜文楷 v1.530、Noto Serif SC（google/fonts 2e61f43），均按 SHA-256 固定 |
| 入口 | `tools/build.py --game <游戏目录>`，工作目录任意 |
| 输出 | `dist/XIII-Classic-CN/`（安装内容）和 `dist/payload-manifest.json`（每个文件的哈希） |
| 可复现程度 | 文本文件和字库按输入确定；贴图编码确定；未做两次构建的逐字节比较 |

本机路径不写进仓库：游戏目录由命令行传入，依赖下载到被忽略的 `deps/`，中间文件在被忽略的 `work/`。

## 步骤

1. 编译插件（输出到 `mongoose/data/system/plugins/XIIIMongooseFix.asi`，该文件不入库）：

   ```powershell
   & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe" mongoose\XIIIMongooseFix.vcxproj -p:Configuration=Release -p:Platform=Win32
   ```

2. 构建补丁：

   ```powershell
   python tools\build.py --game "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic"
   ```

   `build.py` 依次做这些事，任何一步失败都会停下：

   - `tools/deps.py`：下载缺少的依赖，核对 `deps.json` 里的哈希
   - `tools/inputs.py verify`：核对原始文件（游戏已装过补丁时读 `XIII-CN-Backup` 里的原件）。对不上就退出，不写文件；`--allow-unknown-input` 可以跳过，但那样的结果不在支持范围内
   - 解析 `.int`，按 ID 合并译文（`work/tm` 本地翻译记忆优先，其次 `locales/zh-CN/strings`），检查格式符、首尾空格、引号和句末句号，写出本地完整目录 `work/catalog/`
   - 更新只追加的字形表 `locales/zh-CN/glyphs.json`，用 `tools/build_font.py` 生成 `XIIIChinese.u` 和 `glyphs.dat`
   - 用双字节编码重写 `.int`
   - `tools/imgpatch.py` 按 `locales/zh-CN/images.json` 重绘图片文字，并回读校验
   - 复制插件、加载器和许可证文本，写出 `payload-manifest.json`

   正常输出的最后几行：

   ```text
   XIIIMenu.utx: 37 textures redrawn
   XIIIMenuStart.utx: 31 textures redrawn
   XIIIVignettes.utx: 4 textures redrawn
   4691 entries, 0 untranslated, 0 problems
   1564 glyphs
   written ...\dist\XIII-Classic-CN
   ```

3. 检查：

   ```powershell
   python tools\check_style.py "<汉化基准目录>"
   python tools\check_terms.py
   ```

   基准自带的 `validate_catalog.py` 也可以直接跑 `work\catalog\*.json`；格式串会被它标成 `zh_style_review`，项目里用 `check_style.py` 处理，见 [STYLE.md](locales/zh-CN/STYLE.md)。

4. 安装和卸载见 [README](README.md#从源码构建并安装)，事务细节写在 `tools/install.py` 开头的说明里。

## 图片预览

```powershell
python tools\imgpatch.py --preview "<游戏目录>\TexturesPC" work\preview [名称过滤]
```

每组图片输出一张原图与重绘图左右对照的 PNG，只在本地使用，不入库。

## 常见失败

| 现象 | 原因与处理 |
|---|---|
| `originals do not match the supported-input manifest` | 游戏文件不是支持的 Steam 版本，或被其他补丁改过。先卸载其他补丁或在 Steam 里验证游戏文件 |
| `sha256 ... does not match deps.json` | 下载的依赖内容变了，不要改哈希凑数，先确认来源 |
| `CONFLICT ... differs from the supported original` | 安装时发现游戏文件被别的东西改过，安装没有写入任何文件 |
| 编译插件时找不到 MSBuild | 安装 Visual Studio 2022 Build Tools 并勾选“使用 C++ 的桌面开发” |
