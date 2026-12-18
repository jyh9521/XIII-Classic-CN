# 《XIII - Classic》简体中文汉化

面向 Steam 版《XIII - Classic》（2003）的简体中文汉化补丁与可复现构建工程。界面菜单、任务目标、关卡简报、剧情对话、带字贴图、漫画拟声词及过场视频字幕均已完成中文化，并内置完整的高清材质包。

本补丁基于 **[XIII: Mongoose Fix](https://github.com/TGP482/XIII-MongooseFix)**（MIT）开发：中文渲染、视频字幕叠加与界面适配作为其内置模块实现，安装汉化的同时即可获得宽屏、高帧率、原始鼠标输入与高分辨率界面缩放等现代系统修复。

## 支持版本与当前状态

- **当前版本**：**[v1.0.0](https://github.com/jyh9521/XIII-Classic-CN/releases/tag/v1.0.0)**（免安装覆盖版）
- **支持基线**：**Steam 版 `XIII - Classic`（App ID `1170760`）**
- **兼容边界**：GOG 版与早期零售光盘版未经测试；`Unofficial XIII Patch` 等会改动同类核心文件的第三方补丁请勿混装。

> [!NOTE]
> 全量文本、过场视频字幕与已纳入的带字贴图均已完成汉化，但译文尚未逐条对照全部游戏场景完成通关审校，部分高分辨率缩放细节仍在持续复核中。当前已知限制见 [已知问题](docs/KNOWN_ISSUES.md)。

## 下载与安装

前往 [Releases](https://github.com/jyh9521/XIII-Classic-CN/releases) 下载最新的 `XIII-Classic-zh-CN-v*.zip`（覆盖版，无需安装器）：

1. 在 Steam 库中右键点击 **XIII - Classic** → **管理 → 浏览本地文件**，打开游戏根目录。
2. 退出正在运行的游戏，建议先备份游戏目录下的 `system` 和 `TexturesPC` 两个文件夹。
3. 将压缩包内的 `system` 和 `TexturesPC` 解压并复制到游戏根目录，按提示合并文件夹并替换同名文件。
4. 启动游戏，主菜单显示为简体中文即代表安装成功。

> [!TIP]
> 发布包已整合社区高清材质包 *AI Upscaled Textures for XIII - Classic* v1.2.2 的全部贴图，并直接在高清底图上重绘了中文，无需另行安装高清包；此前已安装过该材质包的，直接覆盖即可。

## 卸载与常见问题

- **卸载还原**：删除 `system` 目录下的 `dinput8.dll`、`XIIIChinese.u` 及 `plugins` 文件夹，随后在 Steam 中右键游戏 → **属性 → 已安装文件 → 验证游戏文件的完整性**，其余被替换的文件会自动恢复为原版；也可直接用安装前备份的文件夹覆盖还原。
- **画面只显示左上角／菜单被放大**：Windows 系统显示缩放比例不是 100% 时可能出现。右键点击 `system\XIII.exe` → **属性 → 兼容性 → 更改高 DPI 设置** → 勾选 **替代高 DPI 缩放行为**，并在下拉框中选择 **应用程序**。
- **画面与控制参数**：宽屏视野、帧率上限、窗口化／无边框模式等选项可在 `system\plugins\XIIIMongooseFix.ini` 中修改，也可在游戏内的 Mongoose Fix 设置页调整。

## 汉化范围

| 模块 | 覆盖范围与处理方式 |
| --- | --- |
| 界面、简报与剧情文本 | `system\*.int` 共 39 个文件、4,691 条文本全部译出 |
| 插件菜单与动态名称 | Mongoose Fix 设置页、准星与首领血条角色名、存档列表关卡名（存档文件本身不变，与原版双向兼容） |
| 菜单、档案与场景贴图 | 29 个贴图包共 282 组图像（载入画面、暂停图、警报图、剧情档案、关卡招牌与海报），按原图风格重绘，详见 [图片文字清单](docs/IMAGES.md) |
| 漫画拟声词 | 菜单与敌人头顶的脚步、惨叫、爆炸等漫画特效字按原配色与描边重画 |
| 预渲染过场视频 | 16 段 `.bik` 视频共 180 条实时叠加中文字幕（含画面内英文的顶部小字注释），不改动原视频文件 |

主机平台与旧联机服务（PS2、Xbox Live、`ubi.com`）的残留文本也已一并翻译，但在 PC 单机流程中通常不会触发。

## 从源码构建

本地构建需要 Windows 10/11、Python 3.10+（需安装 `numpy` 与 `Pillow`）、Visual Studio 2022 Build Tools（勾选“使用 C++ 的桌面开发”），以及哈希匹配的 Steam 原版游戏文件。

在仓库根目录打开 PowerShell 执行：

```powershell
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\2022\BuildTools\MSBuild\Current\Bin\MSBuild.exe" mongoose\XIIIMongooseFix.vcxproj -p:Configuration=Release -p:Platform=Win32
python tools\build.py --game "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic" --hd "<高清材质包目录>"
python tools\install.py install "C:\Program Files (x86)\Steam\steamapps\common\XIII - Classic"
```

- 不传 `--hd` 时，脚本会直接在原版分辨率贴图上重绘中文；仅修改文本、字体或字幕后可加 `--keep-images` 复用已生成的贴图。
- 构建前会按 [manifests/inputs-steam.json](manifests/inputs-steam.json) 校验原版文件的 SHA-256，校验不通过不会写出产物。
- `tools\install.py` 采用带事务记录的安装流程，自动将原版文件备份至游戏目录下的 `XIII-CN-Backup`，可执行 `python tools\install.py uninstall "<游戏目录>"` 校验并完整还原。完整构建说明见 [BUILDING.md](BUILDING.md)。

## 参与翻译与问题反馈

- **修改译文**：结构化译文按条目 ID 存放在 `locales/zh-CN/strings/` 下，仅保留原文 SHA-256 指纹，不含游戏英文原文；同源词义区分见 [overrides.json](locales/zh-CN/overrides.json)，固定译名见 [glossary.json](locales/zh-CN/glossary.json)，文本角色与标点规则见 [STYLE.md](locales/zh-CN/STYLE.md)。
- **问题反馈**：提交 [Issues](https://github.com/jyh9521/XIII-Classic-CN/issues) 时，请尽量附上补丁版本（或提交号）、分辨率与系统缩放比例、所在关卡与复现步骤、截图，以及 `system\plugins\XIIIMongooseFix.log`。

## 仓库结构与文档

| 路径 | 说明 |
| --- | --- |
| `mongoose/` | XIII: Mongoose Fix 源码及新增的中文渲染、过场字幕模块 |
| `tools/` | 文本解析、双字节字库生成、贴图逐笔重绘、构建与事务安装脚本 |
| `locales/zh-CN/` | 简体中文译文、字形表、贴图重绘配置、过场字幕与术语表 |
| `manifests/` | Steam 支持版本的原始输入文件大小与 SHA-256 清单 |
| `deps.json` | 加载器、开源字体与汉字笔画数据的版本及 SHA-256 锁定清单 |

相关文档：

- [BUILDING.md](BUILDING.md) — 构建环境、流水线步骤、图像预览与常见报错排查
- [TECHNICAL.md](TECHNICAL.md) — 双字节编码、断行机制、`Engine.dll` 挂钩、字幕叠加与贴图格式
- [docs/IMAGES.md](docs/IMAGES.md) — 带字贴图分类清单、重绘策略与可选 LaMa 补底配置
- [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md) — 离线检查、安装事务验证与实机验收进度记录
- [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) — 已知问题、归因分析与待验证修复项
- [LICENSING.md](LICENSING.md) — 代码、译文、开源字体与第三方组件的许可边界

## 许可与致谢

- 自有构建工具与工程文档采用 [MIT](LICENSE) 许可；`mongoose/` 基于 [XIII: Mongoose Fix](https://github.com/TGP482/XIII-MongooseFix) 修改，沿用 [MIT](mongoose/LICENSE) 许可。
- 中文字库与贴图重绘使用霞鹜漫黑、霞鹜文楷（LXGW）、Noto Serif SC、Noto Sans SC（笔画骨架）及 Fusion Pixel Font（小字点阵），均采用 SIL Open Font License 1.1；汉字笔画路径数据来自 Make Me a Hanzi（Arphic Public License）。
- 发布包整合的高清材质来自社区材质包 *AI Upscaled Textures for XIII - Classic*。
- 原版游戏程序、文本与美术资产版权归原权利人所有。本仓库不包含任何游戏原始文件，发布的补丁包仅供合法持有正版游戏的玩家个人使用。完整条款见 [LICENSING.md](LICENSING.md)。
