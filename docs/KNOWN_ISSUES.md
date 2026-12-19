# 已知问题

本页按汉化基准格式记录当前已知限制与待复测项，将**当前状态**、**严重程度**、**问题归因**与**归因置信度**分开登记，不将待验证修复提前标为已解决。

## XCN-1 系统显示缩放非 100% 时画面裁切放大

- **状态**：`verified`（200% 缩放已验证画面完整；其他缩放比例待补测） · **严重程度**：`high`
- **归因**：`localization`（随补丁分发的插件） · **置信度**：`verified`
- **复现环境**：Windows 11，2880×1800，系统显示缩放 200%，Mongoose Fix 无边框模式
- **现象**：主菜单被整体放大，仅显示左上角区域；中文字库渲染本身正常
- **证据**：实机测试截图；插件日志记录 `Display: 2880x1800 borderless`
- **影响范围**：所有非 100% 的 Windows 显示缩放比例（125%、150%、175%、200% 等）及不同缩放比例的多显示器环境
- **原因**：原版 `XIII.exe` 未声明 DPI 感知，插件按物理像素尺寸创建窗口与后台缓冲区后，又被系统 DWM 按缩放比例二次放大
- **修复进展**：插件已在游戏窗口创建前声明 `PER_MONITOR_AWARE_V2` 级 DPI 感知，并在日志新增 `DPI:` 行输出实际感知模式；待在 100%、150% 等更多缩放比例下补充复测
- **手动兜底方案**：右键 `system\XIII.exe` → **属性 → 兼容性 → 更改高 DPI 设置** → 勾选 **替代高 DPI 缩放行为**，选择由 **应用程序** 执行

## XCN-2 高分辨率菜单文字缩放被跳过

- **状态**：`fix_pending_verification` · **严重程度**：`high`
- **归因**：`localization` · **置信度**：`verified`（由运行日志确认）
- **证据**：插件日志出现 `HudScale: the interface text path was not found, menu text stays at its font size`
- **原因**：中文模块先行挂钩 `Engine.dll` 的 `DrawString` 后覆写了函数入口字节，导致 Mongoose Fix 原有的 `HudScale` 模块按特征码搜索失败
- **修复进展**：自提交 `e26e363` 起，`HudScale` 改为直接串接中文模块保存的 `DrawString` 入口地址；待实机复核运行日志确认该警告消失

## XCN-8 对话气泡文字层层叠印并出现 `#N`／`#C`

- **状态**：`fix_pending_verification` · **严重程度**：`critical`
- **归因**：`localization` · **置信度**：`verified`（`XIII.u` 字节码反汇编与复现截图完全一致）
- **现象**：同一句对白在气泡内外反复叠印多层，行首裸露 `#N` 控制符，长句严重溢出气泡边界
- **原因**：HUD 脚本层按 ASCII 空格切词折行，连续汉字无空格导致整句在索引 `0` 处被冠以 `#N`，触发 `DrawDlg` 分支缺陷，详见 [TECHNICAL.md](../TECHNICAL.md#断行)
- **修复进展**：构建编码时已在允许折行的汉字后自动注入零宽隐式断行空格，并收紧汉字水平字距；待多关卡长对话实机复测

## XCN-3 `MenuScale` 报告丢弃 4 处动态缩放点

- **状态**：`investigating` · **严重程度**：`medium`
- **归因**：`unknown` · **置信度**：`unverified_hypothesis`
- **证据**：插件日志输出 `MenuScale: dropped 4 live site(s) whose bytecode moved`
- **说明**：该逻辑属于 Mongoose Fix 上游原有代码，目前尚不确定未加载中文模块的原版 Mongoose Fix 是否同样存在此日志，需与上游原版单独对照排查

## XCN-9 第六感脚步声“嗒”不显示

- **状态**：`verified`（4K 实机已能看到脚步标记） · **严重程度**：`high`
- **归因**：`upstream`（Mongoose Fix 的 `HudScale`，见上游 [issue 9](https://github.com/TGP482/XIII-MongooseFix/issues/9)），与重绘贴图无关 · **置信度**：`verified`（脚本字节码与 `Engine.dll` 反汇编一致）
- **现象**：站定不动时，敌人脚步处应出现的“嗒”（原文 `TAP`）看不到；分辨率越高越明显
- **原因**：脚步位置由 `SixSenseSkill.Heard` 在 HUD 绘制之外调用 `WorldToScreen` 算出，得到实际像素坐标；随后 `UCanvas::DrawPlayerInfo` 在 HUD 绘制中使用它，又被 `HudScale` 放大一次（2160 行高时为 4.5 倍），绝大多数落到屏幕外。另外原版每画一帧固定扣 0.025，高刷新率下消失过快
- **修复进展**：插件把这一处坐标换算成 HUD 单位，并让淡出速度按 60 帧计时。实机显示的 `TAP` 实际取自图标合集 `XIIIMenu/HUD.HudIcons` 左下角，此前只重绘了 `SFX.sonvisual`，现已一并改为“嗒”

## XCN-4 全量译文尚未完成逐场景人工审校

- **状态**：`open` · **严重程度**：`medium`
- **说明**：尽管已完成一轮全文错位与上下文排查，且术语表与标点检查均已离线通过，但 `locales/zh-CN/strings/` 中的 4,691 条记录在台账中仍处于 `draft` 状态，尚未逐关对照游戏实际演出完成全流程人工审校

## XCN-5 过场视频字幕时间轴与排版待全量实机核验

- **状态**：`draft` · **严重程度**：`medium`
- **说明**：`.bik` 视频本身无内嵌字幕轨，由 `mongoose/source/chinese/subtitles.cpp` 在解码帧上实时叠加 `subtitles.dat` 中的中文字幕。英文台词由音轨听写翻译并按语音识别逐词时间戳对齐，背景配乐较响的段落、疯人院环境低语（`Cine07`）及个别无线电呼号仍可能存在听辨偏差或约半秒以内的起止误差，需在实机播放全部 16 段过场时逐段核对

## XCN-6 少量装饰性或通用缩写贴图保留英文

- **状态**：`deferred` · **严重程度**：`low`
- **说明**：银行转账单、护照、验尸报告及主要关卡标牌均已按原图风格完成逐笔重绘；`SPADS`／`FBI` 等通用缩写、纯装饰贴花、部分档案底层微缩印刷字及未纳入盘点的零星次要贴图保留原貌，具体边界见[图片文字清单](IMAGES.md#保留原文)

## XCN-7 主机平台与旧联机服务残留文本无法实机触发

- **状态**：`wont_fix`（PC 单机环境不可达） · **严重程度**：`cosmetic`
- **说明**：`.int` 中包含的 PS2、Xbox Live 与 `ubi.com` 相关提示已随目录一并译出，但在 Steam PC 版正常流程中不会进入对应界面

## 报告新问题

提交问题反馈时，请尽量附上以下信息以便定位：

1. 游戏版本与补丁版本号（或 Git 提交号）
2. 显示器分辨率、系统显示缩放比例与窗口／全屏模式
3. 所在关卡、触发场景与复现步骤
4. 问题画面截图及 `system\plugins\XIIIMongooseFix.log` 日志文件
5. 卸载汉化恢复原版后，同一场景是否仍出现相同现象
