# 杀手13（XIII - Classic）简体中文汉化

Steam 版《XIII - Classic》（2003）的简体中文汉化补丁。界面、任务目标、简报、剧情对话、带字贴图、敌人头顶的拟声词和过场视频字幕全部中文化，并自带完整的高清材质。**本补丁基于 [XIII: Mongoose Fix](https://github.com/TGP482/XIII-MongooseFix)（MIT）制作**：中文显示做成它的一个模块，汉化和它的宽屏、高帧率、界面缩放等修复一起装。

## 下载和安装

到 [Releases](https://github.com/jyh9521/XIII-Classic-CN/releases) 下载最新的 `XIII-Classic-zh-CN-v*.zip`，这是覆盖版，不需要安装器：

1. 在 Steam 库里右键 XIII - Classic → 管理 → 浏览本地文件，打开游戏目录。
2. 建议先备份游戏目录里的 `system` 和 `TexturesPC` 两个文件夹。
3. 把压缩包里的 `system` 和 `TexturesPC` 复制到游戏目录，提示重复时选“替换”。
4. 启动游戏，主菜单显示中文即安装成功。

补丁已经包含社区高清材质包 AI Upscaled Textures for XIII - Classic v1.2.2 的全部贴图，并在高清贴图上重绘了中文，不需要另装高清包；装过的直接覆盖即可。

**卸载：** 删除 `system` 下的 `dinput8.dll`、`XIIIChinese.u` 和 `plugins` 文件夹，再在 Steam 里“验证游戏文件的完整性”，其余文件会还原成原版。也可以用安装前的备份覆盖回去。

**画面只显示左上角、菜单被放大：** Windows 显示缩放不是 100% 时可能出现。右键 `system\XIII.exe` → 属性 → 兼容性 → 更改高 DPI 设置 → 勾选“替代高 DPI 缩放行为”，选“应用程序”。

## 支持的版本

只支持 Steam 版 XIII - Classic（app 1170760）。GOG 版和老零售版没有测试，Unofficial XIII Patch 等其他补丁会改动同一批文件，不建议同时安装。

## 汉化范围

| 内容 | 状态 |
|---|---|
| 界面、选项、任务目标、简报、对话（`system\*.int`，39 个文件，4691 条） | 已翻译 |
| Mongoose Fix 设置页 | 已翻译 |
| 载入画面、暂停画面、警报图、剧情文件、关卡告示牌和海报 | 按原图重绘，见[图片清单](docs/IMAGES.md) |
| 敌人头顶拟声词（脚步、惨叫、爆炸等） | 已重绘 |
| 存档界面关卡名 | 显示为中文，存档文件本身不变 |
| 过场视频（16 段） | 中文字幕，画面中的英文用顶部小字注释 |

主机版和联机服务相关的文本（PS2、Xbox Live、ubi.com）也一并翻译了，但 PC 版里多半不会出现。已知问题见 [KNOWN_ISSUES](docs/KNOWN_ISSUES.md)。

反馈问题时请附上：补丁版本、关卡和操作步骤、截图，以及 `system\plugins\XIIIMongooseFix.log`。

## 从源码构建

需要 Windows、Python 3.10 以上（`pip install numpy pillow`）和 Visual Studio 2022 Build Tools（C++ 桌面开发）。在仓库根目录用 PowerShell 执行：

```powershell
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe" mongoose\XIIIMongooseFix.vcxproj -p:Configuration=Release -p:Platform=Win32
python tools\build.py --game "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic" --hd "<高清材质包目录>"
python tools\install.py install "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic"
```

不加 `--hd` 时在原版贴图上重绘。构建前会按 [manifests/inputs-steam.json](manifests/inputs-steam.json) 核对原始文件的 SHA-256，`install.py` 会先把原文件备份到游戏目录下的 `XIII-CN-Backup`，用 `python tools\install.py uninstall "<游戏目录>"` 还原。详细步骤见 [BUILDING](BUILDING.md)。

## 参与翻译

译文在 `locales/zh-CN/strings/`，按条目 ID 存放，只有原文的哈希，不含游戏原文。术语表在 [glossary.json](locales/zh-CN/glossary.json)，风格决定在 [STYLE.md](locales/zh-CN/STYLE.md)。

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
- 高清贴图来自社区高清材质包 AI Upscaled Textures for XIII - Classic
- 游戏文本和贴图归原权利人所有。仓库里不包含游戏文件；发布的补丁包仅供已购买正版游戏的玩家使用

详见 [LICENSING](LICENSING.md)。

---

伯翎飞云
https://blog.blfy.cc/
