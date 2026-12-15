# 许可

| 内容 | 位置 | 许可 |
|---|---|---|
| 工具脚本、文档 | `tools/`、`*.md`、`docs/` | MIT，见 [LICENSE](LICENSE) |
| 译文 | `locales/zh-CN/` | 本项目译者的贡献；对游戏原文不产生任何权利 |
| Mongoose Fix 源码及中文模块 | `mongoose/` | MIT，见 [mongoose/LICENSE](mongoose/LICENSE) |
| 游戏文本和贴图 | 不在仓库中 | 归原权利人所有 |

## 第三方组件

| 组件 | 来源 | 版本 | 许可 | 用途 | 随补丁分发 |
|---|---|---|---|---|---|
| XIII: Mongoose Fix | [TGP482/XIII-MongooseFix](https://github.com/TGP482/XIII-MongooseFix) | V1 源码，本项目修改：加入 `source/chinese/`，HudScale 改为可串接中文模块，启动时声明 DPI 感知，删除更新检查 | MIT | 插件 | 是，编译后的 `XIIIMongooseFix.asi` |
| 加载器 `dinput8.dll` | Mongoose Fix V1 发布包（插件代码按 Ultimate ASI Loader 的接口加载，文件本身的来源和许可未逐一核实） | 随 V1 发布包 | 按 Mongoose Fix 发布包 | 加载插件 | 是，未修改 |
| 霞鹜漫黑 LXGW Marker Gothic | [lxgw/LxgwMarkerGothic](https://github.com/lxgw/LxgwMarkerGothic) | v1.015 | SIL OFL 1.1 | 游戏内中文字库、载入画面和警报图 | 字形渲染进 `XIIIChinese.u` 和贴图；不分发字体文件 |
| 霞鹜文楷 / 霞鹜文楷等宽 Medium | [lxgw/LxgwWenKai](https://github.com/lxgw/LxgwWenKai) | v1.530 | SIL OFL 1.1 | 剧情文件图片 | 字形渲染进贴图 |
| Noto Serif SC | [google/fonts](https://github.com/google/fonts/tree/main/ofl/notoserifsc) | 提交 2e61f43 | SIL OFL 1.1 | 暂停画面、请柬、传真、报纸标题 | 字形渲染进贴图 |

版本和哈希固定在 [deps.json](deps.json)。补丁安装时把 Mongoose Fix 的 MIT 许可和三份 OFL 文本放进 `system\plugins\XIIIChinese\licenses\`。

## 生成的文件

补丁里的 `.int`、`.utx` 是在本机由原版游戏文件生成的，含有游戏原有内容，只供已拥有游戏的人在本机使用，不应单独再分发。仓库只保存译文、字形表、图片重绘说明和原文件的哈希。
