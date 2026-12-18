# 许可与第三方组件

## 仓库内容许可划分

| 内容类别 | 仓库路径 | 适用许可与权利说明 |
| --- | --- | --- |
| 构建与校验工具、工程文档 | `tools/`、`*.md`、`docs/` | [MIT License](LICENSE) |
| 简体中文译文与重绘配置 | `locales/zh-CN/` | 本项目贡献者原创；仅针对本地化表达本身，不对原版游戏文本或美术产生任何权利 |
| Mongoose Fix 源码及中文模块 | `mongoose/` | [MIT License](mongoose/LICENSE) |
| 原版游戏程序、文本与贴图 | 不在仓库中 | 版权归原开发商与发行商所有 |

## 第三方组件与字体清单

所有构建期自动拉取的外部组件均在 [deps.json](deps.json) 中固定了精确版本与 SHA-256 校验值：

| 组件名称 | 上游来源 | 锁定版本 | 许可证 | 项目用途 | 是否随补丁分发 |
| --- | --- | --- | --- | --- | --- |
| XIII: Mongoose Fix | [TGP482/XIII-MongooseFix](https://github.com/TGP482/XIII-MongooseFix) | V1 源码（本项目新增 `source/chinese/`、串接 `HudScale`、补充高 DPI 感知声明并移除在线更新检查） | MIT | 核心修复与中文渲染／字幕插件 | 是（编译为 `XIIIMongooseFix.asi`） |
| ASI 加载器 `dinput8.dll` | Mongoose Fix V1 发布包（兼容 Ultimate ASI Loader 接口） | 随 V1 发布包锁定 SHA-256 | 按上游发布包条款 | 启动时引导加载 `.asi` 插件 | 是（未修改二进制） |
| 霞鹜漫黑（LXGW Marker Gothic） | [lxgw/LxgwMarkerGothic](https://github.com/lxgw/LxgwMarkerGothic) | v1.015 | SIL OFL 1.1 | 游戏内主字库、过场字幕、载入画面与警报图 | 仅渲染为字形图集与贴图，不分发原始字体文件 |
| 霞鹜文楷／霞鹜文楷等宽 Medium | [lxgw/LxgwWenKai](https://github.com/lxgw/LxgwWenKai) | v1.530 | SIL OFL 1.1 | 剧情信件、传真与档案图片排版 | 仅渲染进贴图，不分发原始字体文件 |
| Noto Serif SC | [google/fonts](https://github.com/google/fonts/tree/main/ofl/notoserifsc) | 提交 `2e61f43` | SIL OFL 1.1 | 暂停画面、请柬、传真页眉与报纸标题 | 仅渲染进贴图，不分发原始字体文件 |
| Noto Sans SC | [google/fonts](https://github.com/google/fonts/tree/main/ofl/notosanssc) | 提交 `2e61f43` | SIL OFL 1.1 | 场景贴图逐笔手绘的汉字参考骨架 | 仅构建期计算使用，不随补丁分发 |
| Fusion Pixel Font（8/10/12 px） | [TakWolf/fusion-pixel-font](https://github.com/TakWolf/fusion-pixel-font) | v2026.11.10 | SIL OFL 1.1 | 贴图中 13 px 以下极小标签与表格点阵字 | 仅渲染进贴图，不分发原始字体文件 |
| Make Me a Hanzi（`graphics.txt`） | [skishore/makemeahanzi](https://github.com/skishore/makemeahanzi) | 提交 `bddc96d` | Arphic Public License | 场景贴图逐笔重绘的汉字笔画路径数据 | 仅构建期计算使用，不随补丁分发 |

构建补丁时，脚本会自动将 Mongoose Fix 的 MIT 许可证与各开源字体的 OFL 许可全文写入 `system\plugins\XIIIChinese\licenses\` 目录随包附带。

此外，发布版覆盖包整合了社区高清材质包 *AI Upscaled Textures for XIII - Classic* v1.2.2 的贴图资产；本地重绘复杂背景高清贴图时可选调用的 LaMa 图像修复模型采用 Apache-2.0 许可（仅在开发者本机运行，不进入仓库或补丁包）。

## 派生文件边界

构建生成的 `.int` 与 `.utx` 文件由正版原版游戏资产（及可选的高清材质包）派生，包含受版权保护的原始游戏数据，仅供已合法拥有原版游戏的玩家个人安装使用，请勿拆出单独再分发或用于任何商业用途。本仓库仅保存原创译文、字形索引、贴图重绘指令及原版文件校验值。
