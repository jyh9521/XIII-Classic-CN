# 已知问题

字段含义沿用汉化基准：状态、严重程度、归因、归因置信度分开记录。

## XCN-1 显示缩放不是 100% 时画面显示不全

- 状态：verified（200% 缩放下画面完整；其他比例未测）；严重程度：high
- 归因：localization（补丁带的插件），置信度 verified
- 环境：Windows 11，2880×1800，显示缩放 200%，Mongoose Fix 无边框模式
- 现象：主菜单放大，只看得到左上部分；中文能显示
- 证据：测试截图；插件日志显示 `Display: 2880x1800 borderless`
- 影响范围：所有不是 100% 的缩放比例（125%、150%、175%、200% 等）和缩放不同的多显示器
- 原因：`XIII.exe` 未声明 DPI 感知，窗口和后台缓冲区按真实像素设置，Windows 又按缩放比例放大
- 修复：插件在建窗口前声明按显示器的 DPI 感知（v2），与具体比例无关；日志新增 `DPI:` 一行用于确认。待用新版本重测，最好在 100%、150%、200% 各测一次
- 临时办法：在 `XIII.exe` 属性 → 兼容性 → 更改高 DPI 设置 → 勾选“替代高 DPI 缩放行为”，由“应用程序”执行

## XCN-2 菜单界面缩放被跳过

- 状态：fix_pending_verification；严重程度：high
- 归因：localization，置信度 verified（日志）
- 证据：日志 `HudScale: the interface text path was not found, menu text stays at its font size`
- 原因：中文模块先挂钩 DrawString，HudScale 按特征码找不到函数
- 修复：e26e363 起 HudScale 改用中文模块记下的地址。待重测确认日志不再有这行

## XCN-8 对话气泡文字重叠、出现 #N 和 #C

- 状态：fix_pending_verification；严重程度：critical
- 归因：localization，置信度 verified（字节码反汇编与截图一致）
- 现象：同一句话在气泡里重叠画好几遍，行首出现 `#N`，文字超出气泡，气泡左侧还有一层文字
- 原因：HUD 脚本按空格切词换行，中文没有空格，见 [TECHNICAL](../TECHNICAL.md#断行)
- 修复：构建时在汉字后插入不占宽度的断行点，同时收紧汉字字距。待重测

## XCN-3 MenuScale 丢弃 4 处缩放点

- 状态：investigating；严重程度：medium
- 归因：unknown，置信度 unverified_hypothesis
- 证据：日志 `MenuScale: dropped 4 live site(s) whose bytecode moved`
- 说明：这段是 Mongoose Fix 原有代码，尚不清楚未装汉化时是否也会出现。需要在原版 Mongoose Fix 下对比一次

## XCN-4 译文未经审校

- 状态：open；严重程度：medium
- 4691 条全部是草稿（review = draft），没有逐条对照游戏场景审校。术语表和标点规则已检查通过，但这不等于审校

## XCN-5 过场视频字幕未实机验证

- 状态：draft；严重程度：medium
- `.bik` 视频本身没有字幕轨。插件在视频播放时把 `subtitles.dat` 里的中文字幕叠加到每一帧上（`mongoose/source/chinese/subtitles.cpp`）
- 对白是从英语音轨听写后翻译的，时间轴按语音识别的逐词时间估算。音乐盖住的句子、背景人声（Cine07 疯人院里的低语）和个别呼号可能听错，开始和结束时间可能差半秒左右
- 还没在游戏里看过：需要确认字幕显示、时间轴和画面文字的位置

## XCN-6 部分图片文字未处理

- 状态：deferred；严重程度：low
- 银行转账单、护照、验尸单、关卡场景贴图等保留英文，见[图片清单](IMAGES.md#保留原文)

## XCN-7 主机和联机文本无法验证

- 状态：wont_fix（无法测试）；严重程度：cosmetic
- PS2、Xbox Live、ubi.com 相关文本已翻译，但 PC 版不会进入这些界面

## 报告新问题

请附上：游戏版本、补丁提交号、显示分辨率和缩放比例、场景与操作步骤、截图、`system\plugins\XIIIMongooseFix.log`，以及卸载汉化后同一场景是否正常。
