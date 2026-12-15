# 验收记录

判定标准见汉化基准的 ACCEPTANCE。这里只记录本项目各项检查的实际状态。当前可以称为“测试版本”，还不是受支持的发布版。

## 候选版本

| 项目 | 值 |
|---|---|
| 源码 | 本文件所在提交 |
| 输入清单 | `manifests/inputs-steam.json`，SHA-256 `fd6ab22b8774763a6b61bccc82e6ea5101a98007ab84de171a95bfec39de59ec` |
| 载荷 | 本地构建生成的 `dist/payload-manifest.json`，52 个文件；每次构建重新生成，以本地文件为准 |
| 环境 | Windows 11 Pro 26H2（build 26300），Python 3.15.2，numpy 2.5.5，Pillow 13.0.0，MSBuild 17（VS 2022 Build Tools） |
| 测试机 | Ryzen 9 8945HS，RTX 4070 Laptop，2880×1800，显示缩放 200% |

## 各关卡状态

| 关卡 | 状态 | 证据 |
|---|---|---|
| G0 输入 | pass（支持的输入）；not_run（错误版本、改动 1 字节、缺文件的反例） | `python tools/inputs.py verify <游戏目录>` 输出 `inputs match the manifest`，退出码 0 |
| G1 数据 | pass（离线） | `build.py`：4691 条，0 未翻译，0 问题；`check_style.py`：2966 条 other 文本，0 未处理，3 条记录在案的键名判定；`check_terms.py`：29 个术语，0 处禁用译法；基准 `validate_catalog.py` 逐个目录 PASS（格式串的 review 项由 `check_style.py` 处理） |
| G2 资源 | pass（部分） | 贴图写回后逐张回读解码，平均误差不超过 6；包大小不变。`.int` 重写未做“零改动往返”比较 |
| G3 实机 | fail | 主菜单能显示中文；在 200% 缩放的笔记本上画面不完整（XCN-1），菜单缩放被跳过（XCN-2）。修复已提交，待重测 |
| G4 分发 | not_run（发布包）；pass（源码安装脚本在副本上的测试） | 见下 |

### 安装脚本测试（游戏文件副本，非发布包）

在一份复制出来的游戏文件上依次执行，结果均符合预期：

| 用例 | 结果 |
|---|---|
| 从旧版安装状态升级 | `48 files verified, 5 written` |
| 重复安装 | `48 files verified, 0 written` |
| 安装后改动 `system/XIII.int` 再卸载 | 报 `CONFLICT changed after install`，未改动任何文件 |
| `uninstall --force` | 全部还原，`inputs.py verify` 通过 |
| 从原版干净安装再卸载 | `48 files verified, 48 written`，卸载后输入哈希全部一致 |

中断安装、磁盘空间不足、权限不足的用例没有测试。（当时载荷为 48 个文件，之后加入许可证文本变为 52 个。）

## 覆盖率

| 内容 | 总数 | 已翻译 | 已审校 | 实机观察 |
|---|---|---|---|---|
| 文本条目 | 4691 | 4691（100%） | 0（0%） | 少量主菜单条目，未逐条记录 |
| 图片 | 60 张已纳入，另有保留和未盘点的部分 | 60 | 0 | 0 |
| 视频字幕 | 16 段视频，159 条（对白 125 条，画面文字 34 条） | 159（100%） | 0（0%） | 0 |

## 下一轮实机测试

1. 启动游戏，确认主菜单完整、居中，中文清晰；日志里没有 `HudScale: the interface text path was not found`
2. 依次打开选项、按键设置、Mongoose Fix 设置页，查看文字是否溢出或被截断
3. 开新游戏，看开场对话字幕、任务目标和第一个载入画面
4. 按 Esc 看暂停画面；在菜单里打开“阴谋”文件，查看重绘过的信件
5. 看任意一段过场视频（例如新游戏开场、第一关结束后的 FBI 办事处），确认底部有对白字幕、地点和章节标题有中文，字幕不闪烁、不错位
6. 存档、读档，确认存档名里的中文正常
7. 每一步截图，测试后附上 `system\plugins\XIIIMongooseFix.log`
