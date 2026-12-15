# 杀手13（XIII - Classic）简体中文汉化

Steam 版《XIII - Classic》（2003）的简体中文汉化，包括界面、任务目标、简报、剧情对话和带文字的图片。中文显示做成 [XIII: Mongoose Fix](https://github.com/TGP482/XIII-MongooseFix)（MIT）里的一个模块，汉化和它的宽屏、高帧率、界面缩放等修复一起装。

**状态：开发中的测试版本，还没有发布安装包。** 全部 4691 条文本都有译文，但都还是未经审校的草稿；游戏内验证刚刚开始，目前只确认过主菜单能显示中文。各项检查的实际结果见[验收记录](docs/ACCEPTANCE.md)，已知问题见 [KNOWN_ISSUES](docs/KNOWN_ISSUES.md)。

## 支持的版本

只支持 Steam 版 XIII - Classic（app 1170760）。构建前会按 [manifests/inputs-steam.json](manifests/inputs-steam.json) 核对 45 个原始文件的 SHA-256，对不上就不写任何文件。GOG 版和老零售版没有测试，Unofficial XIII Patch 等其他补丁会改动同一批文件，不建议同时安装。

## 从源码构建并安装

现在没有现成的安装包，需要在本机构建。准备：

- Windows，Python 3.10 以上，`pip install numpy pillow`
- Visual Studio 2022 Build Tools（C++ 桌面开发），用来编译插件

在仓库根目录用 PowerShell 执行：

```powershell
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe" mongoose\XIIIMongooseFix.vcxproj -p:Configuration=Release -p:Platform=Win32
python tools\build.py --game "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic"
python tools\install.py install "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic"
```

`build.py` 第一次运行会下载固定版本的字体和 Mongoose Fix 加载器并核对哈希（见 [deps.json](deps.json)），然后生成 `dist\XIII-Classic-CN`。`install.py` 在覆盖任何文件之前先把原文件备份到游戏目录下的 `XIII-CN-Backup`，遇到被其他补丁改过的文件会停下，不写入任何文件。详细步骤和输出见 [BUILDING](BUILDING.md)。

## 卸载

```powershell
python tools\install.py uninstall "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic"
```

卸载会还原所有被替换的原文件、删除新增文件，并核对还原后的哈希。安装后又被改过的文件会列出来，不会被覆盖；确认要还原时加 `--force`。`python tools\install.py status "<游戏目录>"` 可以查看每个文件的状态。

## 汉化范围

| 内容 | 状态 |
|---|---|
| 界面、选项、任务目标、简报、对话（`system\*.int`，39 个文件，4691 条） | 已翻译，草稿 |
| Mongoose Fix 设置页（39 条） | 已翻译，草稿 |
| 载入画面、暂停画面、警报图、剧情文件（60 张图，72 个贴图） | 已重绘，见[图片清单](docs/IMAGES.md) |
| 拟声词、标志、文件夹封面、护照、银行转账单、关卡场景贴图 | 保留原文，原因见图片清单 |
| 过场视频（`.bik`，16 段） | 对白和画面英文都加了中文字幕（159 条），草稿，未实机验证 |

主机版和联机服务相关的文本（PS2、Xbox Live、ubi.com）也一并翻译了，但 PC 版里多半不会出现，无法验证。

## 参与翻译

译文在 `locales/zh-CN/strings/`，按条目 ID 存放，只有原文的哈希，不含游戏原文。术语表在 [glossary.json](locales/zh-CN/glossary.json)，风格决定在 [STYLE.md](locales/zh-CN/STYLE.md)。改完后运行构建和检查：

```powershell
python tools\build.py --game "<游戏目录>"
python tools\check_terms.py
python tools\check_style.py "<汉化基准目录>"
```

反馈问题时请附上：游戏版本、提交号、场景和操作步骤、截图，以及 `system\plugins\XIIIMongooseFix.log`。

## 文档

- [BUILDING](BUILDING.md)：构建环境、输入、命令和输出
- [TECHNICAL](TECHNICAL.md)：编码、插件挂钩、文本和贴图格式
- [docs/IMAGES.md](docs/IMAGES.md)：图片文字清单与处理方式
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md)：各项检查的状态和证据
- [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)：已知问题
- [LICENSING](LICENSING.md)：许可和第三方组件

## 许可与致谢

- `mongoose/` 是 XIII: Mongoose Fix 的源码加上中文模块，沿用 MIT 许可（[mongoose/LICENSE](mongoose/LICENSE)）
- 字体：霞鹜漫黑、霞鹜文楷（LXGW），Noto Serif SC，Noto Sans SC（笔画骨架），Fusion Pixel Font（小字点阵），均为 SIL OFL 1.1
- 游戏文本和贴图归原权利人所有，仓库里不包含游戏文件，补丁文件在本机由原文件生成

详见 [LICENSING](LICENSING.md)。
