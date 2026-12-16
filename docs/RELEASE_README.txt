《XIII - Classic》（杀手13）简体中文汉化补丁

本补丁基于 XIII: Mongoose Fix（https://github.com/TGP482/XIII-MongooseFix，MIT 许可）制作，中文显示作为它的一个模块实现，补丁内已附带该插件。

适用版本
  Steam 版 XIII - Classic。GOG 版、老零售版没有测试。
  不要和 Unofficial XIII Patch 等其他改动游戏文件的补丁同时使用。

汉化内容
  - 界面、选项、任务目标、简报、剧情对话、教程提示，全部文本中文化
  - 载入画面、暂停画面、警报图、剧情文件、关卡里的告示牌和海报等带字贴图，按原图重绘成中文
  - 敌人头顶的拟声词（脚步“嗒嗒”、惨叫“啊啊啊”等）重绘成中文
  - 16 段过场视频加中文字幕，画面里的英文用顶部小字注释
  - 存档界面的关卡名显示为中文（存档文件本身不变，换回英文版也能读）
  - 内置 XIII: Mongoose Fix 插件：宽屏、高帧率、高分辨率下的菜单和界面缩放修正

高清材质
  补丁自带完整的社区高清材质包（AI Upscaled Textures for XIII - Classic v1.2.2），
  并在高清贴图上重绘了中文，不需要另外安装高清材质包。
  已经装过这个高清材质包的，直接覆盖即可。

安装
  1. 在 Steam 库里右键 XIII - Classic → 管理 → 浏览本地文件，打开游戏目录。
  2. 建议先把游戏目录里的 system 和 TexturesPC 两个文件夹复制一份备份。
  3. 把压缩包里的 system 和 TexturesPC 两个文件夹直接复制到游戏目录，提示重复时选“替换”。
  4. 启动游戏。主菜单显示中文即安装成功。

卸载
  1. 删除游戏目录 system 文件夹下的 dinput8.dll、XIIIChinese.u 和 plugins 文件夹。
  2. 在 Steam 里右键游戏 → 属性 → 已安装文件 → 验证游戏文件的完整性，Steam 会把其余文件还原成原版。
  也可以直接用安装前备份的两个文件夹覆盖回去。

常见问题
  - 画面只显示左上角一部分、菜单被放大：Windows 显示缩放不是 100% 时可能出现。
    右键 system\XIII.exe → 属性 → 兼容性 → 更改高 DPI 设置 → 勾选“替代高 DPI 缩放行为”，选“应用程序”。
  - 宽屏、帧率、窗口模式等设置在 system\plugins\XIIIMongooseFix.ini 里修改。
  - 游戏里遇到英文没翻、文字出框或贴图问题，请记下关卡、操作步骤并截图，
    附上 system\plugins\XIIIMongooseFix.log 反馈。

致谢与许可
  - XIII: Mongoose Fix（MIT 许可）https://github.com/TGP482/XIII-MongooseFix
  - 字体：霞鹜漫黑、霞鹜文楷（LXGW）、Noto Serif SC、Noto Sans SC、Fusion Pixel Font（均为 SIL OFL 1.1）
  - 高清贴图来自社区高清材质包 AI Upscaled Textures for XIII - Classic
  - 各组件许可证见 system\plugins\XIIIChinese\licenses
  - 汉化源码与问题反馈：https://github.com/jyh9521/XIII-Classic-CN
  本补丁为爱好者免费制作，仅供已购买正版游戏的玩家使用，请勿用于商业用途。
  游戏版权归原开发商和发行商所有。

伯翎飞云
https://blog.blfy.cc/
