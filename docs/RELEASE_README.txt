《XIII - Classic》简体中文汉化补丁

本补丁基于 XIII: Mongoose Fix（https://github.com/TGP482/XIII-MongooseFix，MIT 许可）制作：中文渲染、视频字幕叠加与界面适配均作为其内置模块实现，补丁包内已完整附带该插件。

适用版本
  仅支持 Steam 版 XIII - Classic（App ID 1170760）。GOG 版与早期零售版未经测试。
  请勿与 Unofficial XIII Patch 等会修改同类游戏文件的其他补丁混装。

汉化内容
  - 界面菜单、选项、任务目标、关卡简报、剧情对话与教程提示全部中文化
  - 载入画面、暂停画面、警报图、剧情信件档案及关卡招牌海报等带字贴图，按原图风格重绘为中文
  - 菜单及敌人头顶的漫画拟声词（脚步“嗒嗒”、惨叫“啊”、爆炸“轰隆”等）重绘为中文
  - 16 段预渲染过场视频实时叠加中文字幕，画面内的英文附顶部小字注释
  - 准星与首领血条角色名、存档列表关卡名均显示为中文（存档文件本身不变，换回英文原版仍可正常读取）
  - 内置 XIII: Mongoose Fix 插件：包含宽屏、高帧率、原始鼠标输入及高分辨率界面缩放修复

高清材质
  补丁已内置完整的社区高清材质包（AI Upscaled Textures for XIII - Classic v1.2.2），
  并直接在高清贴图底图上完成了中文重绘，无需另行安装高清材质包。
  此前已安装过该高清材质包的，直接覆盖即可。

安装步骤
  1. 在 Steam 库中右键点击 XIII - Classic → 管理 → 浏览本地文件，打开游戏根目录。
  2. 退出游戏，建议先将游戏目录下的 system 和 TexturesPC 两个文件夹复制备份。
  3. 将压缩包内的 system 和 TexturesPC 两个文件夹复制到游戏根目录，提示文件重复时选择“替换”。
  4. 启动游戏，主菜单显示为中文即安装成功。

卸载还原
  1. 删除游戏目录 system 文件夹下的 dinput8.dll、XIIIChinese.u 以及 plugins 文件夹。
  2. 在 Steam 库中右键游戏 → 属性 → 已安装文件 → 验证游戏文件的完整性，Steam 会自动将其余文件还原为原版。
  也可以直接用安装前备份的 system 和 TexturesPC 文件夹覆盖还原。

常见问题
  - 画面只显示左上角一部分、菜单被放大：Windows 系统显示缩放比例不是 100% 时可能出现。
    右键 system\XIII.exe → 属性 → 兼容性 → 更改高 DPI 设置 → 勾选“替代高 DPI 缩放行为”，并在下拉框中选择“应用程序”。
  - 宽屏视野、帧率上限、窗口／无边框模式等参数，可在 system\plugins\XIIIMongooseFix.ini 中修改，也可在游戏内设置页调整。
  - 游玩时若遇到英文漏翻、文字出框或贴图异常，欢迎记录所在关卡与操作步骤并截图，
    附上 system\plugins\XIIIMongooseFix.log 提交反馈。

致谢与许可
  - XIII: Mongoose Fix（MIT 许可）：https://github.com/TGP482/XIII-MongooseFix
  - 开源字体：霞鹜漫黑、霞鹜文楷（LXGW）、Noto Serif SC、Noto Sans SC、Fusion Pixel Font（均为 SIL OFL 1.1）
  - 高清贴图底图来自社区高清材质包 AI Upscaled Textures for XIII - Classic
  - 随附组件许可证全文位于 system\plugins\XIIIChinese\licenses
  - 汉化源码与问题反馈：https://github.com/jyh9521/XIII-Classic-CN
  本补丁由爱好者免费制作，仅供已购买正版游戏的玩家个人使用，请勿用于任何商业用途。
  原版游戏及其文本、美术资产版权归原开发商与发行商所有。

伯翎飞云
https://blog.blfy.cc/
