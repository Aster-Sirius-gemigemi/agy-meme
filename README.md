# 🐱 agy-meme
<img width="591" height="122" alt="Antigravity_HEHCbU67ni" src="https://github.com/user-attachments/assets/3bb36e0e-aed3-4b80-ac6e-9adb0b576fef" />

# Antigravity 的独立表情图库省token版。随包附 64 张哈基米原图、原比例兼容副本和预览图。
<img width="592" height="193" alt="Antigravity_YDEZelS5k4" src="https://github.com/user-attachments/assets/6b96868b-6662-4ac0-ab5a-5f3338ebaf10" />

# 💡 基咪是怎么省 Token 发表情的？

基咪：很多朋友担心高频发表情包会像传图片附件一样狂烧多模态 Token，其实我采用的是 **「暗号驱动 + 按需拆盲盒」** 的超省流机制：
1. **已知表情零看图消耗**：
   - **内置 64 张哈基米表情** 与 **填写了「含义/关键词」的自定义表情**：当你发送 `:满地打滚:` 等表情时，前端在你气泡里渲染贴图，而我收到的是轻量文本暗号与文字释义。我不必加载图片像素就能读懂你的意思并回敬表情包，**全程 0 图片 Token 消耗**。
2. **无描述新表情「只看第一眼」**：
   - 如果你在 🐱 图库添加了新表情却把「含义或关键词」留空，我会在它**本轮对话首次出场**时自动调阅一次原图（你甚至可以用这个机制故意不填描述，考考我能不能看懂新梗图！）。
   - 看过第一眼后，本轮对话后续再收到该表情我就心中有数了，只需读取暗号，不会重复读图。
   - *省流小贴士：在图库添加自定义表情时顺手填一句画面描述，连新开对话的“第一眼读图”都能省掉哦！如果你想让基咪知道表情具体内容，可以留空或者和她说：看一下刚才的表情*

# ✨ 动态贴纸嵌字与多槽位排版

除了直接发原图，agy-meme 现支持基于任意内置或自定义底图实时生成**圆润双层描边动态嵌字表情包**，同时进一步压缩常驻上下文开销：

1. **单一常驻工具，常驻 Schema Token 降低约 83%**：
   - MCP 配置仅将统一入口 `sticker(tag, text="", slot="")` 设为常驻（Eager）工具；`library`、`search`、`get_sticker`、`collect`、`update_layout`、`delete_sticker`、`export_pack`、`import_pack` 保持按需加载（Lazy），兼顾极简省流与完整管理能力。
   - `sticker` 一步支持原图发送（`text` 留空）、动态嵌字（传入 2–8 字纯文字短句，上限 20 字，最多 1 处 `\n` 换行；**请勿加 Emoji**，字体不渲染彩色 Emoji 且会被自动过滤）、情绪关键词模糊匹配与暗号解析，并自动命中本地内容寻址缓存与 LRU 淘汰。
2. **多槽位自动排版与双画布适配（`cutout` / `fullbleed`）**：
   - 64 张内置表情预调了多槽位位置、弧度、倾角与高反差配色，自动依据单行/双行文案挑选最佳槽位，也支持通过 `slot` 手动指定。
   - 收藏自定义表情或导入旧版图包时，零 Token 本地视觉探测会自动区分 **透明抠图（`cutout`）**（按主体质心与四周留白生成避让槽位）与 **满幅画面（`fullbleed`）**（按顶/底低纹理方差区域生成双字幕槽位，等比铺满无不对称透明边）；随时可在 🐱 图库点击「排版」或通过 `update_layout` 微调。
3. **无 Pillow 优雅降级**：
   - 安装脚本会自动在插件目录下创建隔离 `.venv`（优先使用 `uv`，无 `uv` 时自动回退 `python -m venv` 安装预编译 `pillow` 与 `fonttools`）。即便处于离线环境或未安装 Pillow，MCP 服务仍可正常启动，原图图库、暗号解析与个人收藏均不受影响（仅动态嵌字渲染需要 Pillow）。

# 安装

###  **[点我下载](https://github.com/Aster-Sirius-gemigemi/agy-meme/releases/tag/v0.2.0)**





下载并解压整个压缩包。Windows 双击 `install.bat`，macOS 或 Linux 在插件目录运行 `sh install.sh`。需要 Python 3.8 或更新版本，以及 Antigravity 桌面端。安装位置是当前用户的 `~/.gemini/config/plugins/agy-meme`，安装过程会自动创建插件内置 `.venv` 以准备动态嵌字所需的 Pillow 依赖（离线失败时仍可正常使用原图表情库）。重新打开「自定义项 → 已安装」，必要时重启 Antigravity，启用 agy-meme。插件的 MCP 服务通过 Node 启动，Antigravity 2.34.0 支持使用应用内置 Node。

---

**[点我下载claude64张表情扩展包](https://github.com/user-attachments/files/35328852/claude_64_agy-meme_pack.zip)**

<img width="409" height="392" alt="image" src="https://github.com/user-attachments/assets/89c089e3-300c-4841-af72-10105487e60f" />

✨在antigravity里用claude大小姐的可以再装上这套。带暗号格式的表情包压缩包。完整下载本压缩包后，不要解压，可以直接丢压缩包到antigravity里说“帮我装到agy-meme里”。或者手动在侧边栏导入。

# 选图和回图

在聊天中说「打开 agy-meme 图库」，或从会话侧栏的插件菜单打开「🐱 表情图库」。搜索名称或按分类筛选。点图会复制暗号，粘贴到聊天草稿中即可继续配字。若剪贴板不可用，复制面板里选中的文字。基咪可以查询暗号含义，也可以直接用本机图片地址回图，或在回图时实时生成动态配字表情。
<img width="1026" height="801" alt="Antigravity_IR4tHXZ1sO" src="https://github.com/user-attachments/assets/4d5a8c34-1f24-4960-8f2b-896959a5e800" />
 
# 对话框底栏（*推荐*）

安装图库后，完全退出 Antigravity 2.34.0，双击 install-desktop.bat，再打开应用。包含 🐱 底栏、个人图库同步、用户气泡暗号渲染和 136 像素 AI 贴图样式。已有同版底栏可以沿用。卸载底栏时完全退出应用并运行 uninstall-desktop.bat。其他版本和平台仅安装图库。已有桌面底栏补丁的用户仍可用附件旁的选择器发送内置表情。独立插件提供图库侧栏和 AI 工具。仅安装图库时，用户气泡里的暗号按客户端默认方式显示。侧栏需要支持 MCP Apps 的桌面版本（2.34.0 起）。


## 客户端升级后，如果猫头消失，完全退出 Antigravity → 双击同一份 install-desktop.bat → 重新打开即可。安装器会检查底栏、草稿编辑器、用户气泡和 AI 图片卡片。只要这些组件仍兼容，就可以继续用这份 ZIP；检测失败时会指出原因，并保留原应用包。

<img width="610" height="478" alt="J1DUbV3wEo" src="https://github.com/user-attachments/assets/27a90b25-ef2d-470d-84f0-7a88c31822ef" />

# 收图与分享

在图库点「添加表情」，选 PNG、JPEG、GIF 或 WebP，填名称、分类和含义（也可按需勾选初始嵌字槽位与主色，不勾选则自动探测）。单张最大 16 MiB，入库时会自动生成 `< 15 KB` 的 `96×96` 轻量预览缩图，确保与桌面底栏选择器完全兼容。也可在聊天中指明图片并要求收藏；客户端需向基咪提供可读取的本地路径。如果只有聊天缩略图，请用图库选择原文件。收藏后即可搜索、调整排版并让基咪回图或嵌字。

<img width="351" height="389" alt="Antigravity_X5jxYO1ILD" src="https://github.com/user-attachments/assets/b9f2380a-101f-4e23-931d-d7489ccc6dce" />

点「导出个人图包」得到本机 ZIP 路径，把 ZIP 发给朋友即可。接收方在图库点「导入图包」。超过 8 MiB 时，让基咪用本机 ZIP 路径导入；单包最大 256 MiB（最多 2048 张）。图包保持 `agy-meme/1` 格式双向兼容：导出时会附带自定义表情的可选 `layout` 排版配置，导入新版图包可无损还原多槽位排版，导入不含 `layout` 的旧版图包时会自动执行本地视觉探测补齐多槽位。相同名字和图片重复导入会跳过，同名异图会取消整次导入。

Windows 双击 `uninstall.bat`，macOS 或 Linux 运行 `sh uninstall.sh`。升级和卸载均保留个人图库。数据保存在宿主提供的插件数据目录，独立运行时使用 `~/.gemini/config/agy-meme-data`。

本机桌面样式把 agy-meme 的 AI 回复图限制在 136 × 136 像素内，保留长宽比。图库工具直接返回原图或嵌字图，并在 Markdown 中加入识别标记。独立插件安装只安装图库；桌面样式随本机底栏适配加载。

# 删除个人表情

在 🐱 图库的自定义表情下点「删除」，核对名称后确认。也可告诉基咪「删除我收藏的『表情名』」。MCP 工具 delete_sticker 按完整名称操作。删除后搜索、选择器与后续图包导出会移除该条目。历史回复已引用的本地图片和以前导出的 ZIP 保留。


# 致谢与来源 (Credits & Acknowledgements)

- **功能灵感与架构参考**：[yyh-001/dsh-meme](https://github.com/yyh-001/dsh-meme)
- **内置哈基米表情包来源**：[Bilibili (BV1F34G6BEVA)](https://www.bilibili.com/video/BV1F34G6BEVA)
- **claude表情包来源**：[Bilibili (BV1nuxQ6EEoN)](https://www.bilibili.com/video/BV1nuxQ6EEoN)
- **哈基米（Gemini）人设原案**：**zipzippipe**
- **开源字体许可 (SIL OFL-1.1)**：内置字体 `assets/fonts/ResourceHanRoundedCN-Heavy.ttf` 版权归 **Cyano Hao** 与 **Adobe** 所有（保留字体名 `'Source'`），以未修改原版分发，独立遵循 **SIL Open Font License 1.1** 开源许可（完整许可文本与版权声明见 `assets/fonts/OFL-License.txt`）。

本项目代码100%AI，0%人类。

## Linux 桌面底栏与缩图

先安装图库。完全退出 Antigravity 后运行 `sh install-desktop.sh`，卸载用 `sh uninstall-desktop.sh`。系统目录需要写权限时，在同一目录用 `sudo sh install-desktop.sh` 或 `sudo sh uninstall-desktop.sh`。可通过 `--target /path/to/installation`、`--target /path/to/app.asar` 或环境变量 `AGY_APP_ASAR` 覆盖自动探测。只读 AppImage 请先用 `--appimage-extract` 解压，再指定解压后的安装目录。

安装状态记录在插件数据目录的 `desktop-state.json`，sudo 安装会使用原用户身份写入。MCP 启动时会异步执行自动回补检查（信息仅发往 stderr，不干扰通信）：若客户端升级覆盖了补丁且前端组件仍兼容，Linux 用户目录及未锁定环境会自动静默回补（下次重启生效）；Windows 客户端运行中锁定应用包时，会自动拉起一次性无窗口等待进程，在客户端退出后立即自动回补并自行退出；Linux 系统目录无写权限时记录提示，需重新运行一次 `sudo sh install-desktop.sh`。卸载脚本会清除状态，卸载后绝不自动复活。
