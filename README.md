<div align="center">

<img src="logo.png" width="96" alt="agy-meme logo" />

# 🐱 agy-meme

**为 Antigravity 打造的独立省 Token 表情图库插件**  
内置 64 张哈基米表情 · 0 图片 Token 暗号驱动 · 三档动态嵌字与自定义字体 · 实时大小调节

<p>
  <img src="https://img.shields.io/badge/内置表情-64%20张哈基米-7b4dff?style=flat-square" alt="64 stickers" />
  <img src="https://img.shields.io/badge/已知表情消耗-0%20图片%20Token-10b981?style=flat-square" alt="0 image token" />
  <img src="https://img.shields.io/badge/平台支持-Windows%20%7C%20macOS%20%7C%20Linux-3b82f6?style=flat-square" alt="platforms" />
  <img src="https://img.shields.io/badge/代码成分-100%25%20AI%20%2F%200%25%20人类-f59e0b?style=flat-square" alt="100% AI" />
</p>

<p>
  <a href="#-快速安装">快速安装</a> ·
  <a href="#-省-token-原理">省 Token 原理</a> ·
  <a href="#-动态嵌字三档开关与自定义字体">动态嵌字与字体</a> ·
  <a href="#-桌面底栏与显示大小调节推荐">桌面底栏与缩放</a> ·
  <a href="#-收图排版与图包分享">图库与分享</a> ·
  <a href="#-致谢与开源许可">致谢</a>
</p>

<img width="1920" height="1080" alt="agy-meme-v1-cover-16x9" src="https://github.com/user-attachments/assets/65b8a8f2-9eca-4238-bde8-5daef7c2515e" />


<br />

<img width="592" height="193" alt="Antigravity_YDEZelS5k4" src="https://github.com/user-attachments/assets/6b96868b-6662-4ac0-ab5a-5f3338ebaf10" />

</div>

---

## ✨ 核心特性一览

| 功能模块 | 亮点说明 |
| :--- | :--- |
| **✨ 表情包工坊** | 🐱 图库内置 **造新图包** 工坊：可编辑表情清单 + Gemini (Nano Banana) / GPT 双引擎提示词引子 + 无字/一步/两段式加字 + 上传整板大图自动切图去底建独立图包！ |
| **多图包分级管理** | 内置 **哈基米（64 张）** + 可选 **Claude 大小姐（64 张）**，支持「未分类图包」与导入图包独立分包浏览、开关隐藏、按包导出/删除。 |
| **省流暗号驱动** | 内置与带描述的自定义表情全程 **0 图片 Token 消耗**；单一常驻 MCP 入口 `sticker`，常驻 Schema Token 降低约 83%。 |
| **三档嵌字 + 自定义字体** | 🐱 图库顶部内置 **不嵌字 / 适度 / 全开** 三档开关，支持导入本地 `.ttf / .otf / .ttc` 字体，自带圆润加粗与干净双层描边。 |
| **桌面底栏 + 实时缩放 + 自动更新** | 输入框旁挂载 🐱 选图按钮（含**最近常用**分组）与 **`64px–280px` 实时大小滑块**；图库内置 GitHub 新版本更新提醒。 |

---

## 🚀 快速安装

> 📦 **插件下载**：👉 **[点我前往 Releases 下载最新版（自动指向 Latest）](https://github.com/Aster-Sirius-gemigemi/agy-meme/releases/latest)**  
> 环境要求：Python 3.8+ 与 Antigravity 桌面端（2.34.0 及以上，使用应用内置 Node 启动 MCP 服务）。

新用户安装只需 **两步**：

### 第 1 步：安装插件本体（必选）
1. 下载并解压压缩包。
2. **Windows**：双击 `install.bat`；**macOS / Linux**：在插件目录运行 `sh install.sh`。
   - 插件会安装至 `~/.gemini/config/plugins/agy-meme`，并自动创建隔离 `.venv` 准备动态嵌字所需的 `pillow` / `fonttools`（离线或无 Pillow 时自动优雅降级，原图图库照常可用）。
3. 打开 Antigravity 的 **「自定义项 → 已安装」**（必要时重启应用），启用 `agy-meme`。

### 第 2 步：安装桌面底栏 🐱 猫头与实时缩放（强烈推荐）
1. **完全退出** Antigravity 桌面端。
2. **Windows**：双击 `install-desktop.bat`；**macOS / Linux**：运行 `sh install-desktop.sh`。
3. 重新打开 Antigravity，输入框旁即出现 🐱 选图猫头，同时解锁用户气泡暗号渲染、AI 贴图无边框样式与实时显示大小调节。

> **客户端升级后如果猫头消失**：完全退出 Antigravity → 重新双击同一份 `install-desktop.bat`（或运行 `sh install-desktop.sh`）→ 重开即可。安装器会先校验前端组件兼容性，失败时自动保留原应用包。

---

### 🎀 内置可选：Claude 64 张表情包

`v0.3.0` 起已将 **64 张 Claude 大小姐表情直接内置为可选图包**！无需再单独下载压缩包，打开 🐱 图库顶部图包栏点击 **`内置 · Claude (64)` → 开启此内置包** 即可一键启用。

*(仍保留独立 ZIP 供旧版用户下载：[claude_64_agy-meme_pack.zip](https://github.com/user-attachments/files/35328852/claude_64_agy-meme_pack.zip))*

<div align="center">
  <img width="409" height="392" alt="Claude 64 stickers pack" src="https://github.com/user-attachments/assets/89c089e3-300c-4841-af72-10105487e60f" />
</div>

---

## 💡 省 Token 原理

> **基咪**：很多朋友担心高频发表情包会像传图片附件一样狂烧多模态 Token，其实我用的是 **「暗号驱动 + 按需拆盲盒」** 的超省流机制：

1. **已知表情零看图消耗**  
   内置 64 张哈基米表情与填写了「含义/关键词」的自定义表情：你发送 `:满地打滚:` 时，前端在你气泡里渲染贴图，而 AI 收到的是轻量文本暗号与文字释义，**全程 0 图片 Token 消耗**。
2. **无描述新表情「只看第一眼」**  
   如果你在 🐱 图库添加了新表情却把「含义或关键词」留空，AI 会在它**本轮对话首次出场**时自动调阅一次原图（你甚至可以故意留空考考它看不看得懂新梗图！），看过第一眼后本轮后续只需读暗号，不再重复看图。
3. **单一常驻工具 + 短哈希缓存**  
   MCP 仅将统一入口 `sticker(tag, text="", slot="")` 设为常驻（Eager），其余管理工具全部按需加载（Lazy），常驻 Schema Token 降低约 **83%**；自定义表情与嵌字缓存均采用 12–16 位短哈希文件名，省 Token 且避免超长十六进制串诱发大模型复读循环。

---

## 🎨 动态嵌字、三档开关与自定义字体

除了直接发无字原图，`agy-meme` 支持基于任意内置或自定义底图实时合成**圆润加粗、干净双层描边**的动态嵌字贴纸：

- **三档嵌字开关（就在 🐱 图库顶部）**：
  - **不嵌字**：硬拦截，始终发送干干净净的无字原图。
  - **适度（默认）**：日常默认发无字原图，仅在你要求配字/斗图时按需嵌字。
  - **全开**：鼓励 AI 每张图都配短句动态斗图。
- **自定义本地字体（`+ 导入字体`）**：
  - 在三档开关旁选择字体，或点击 **`+ 导入字体`** 导入你自己的 `.ttf / .otf / .ttc` 字体文件（如自己购买的可爱商用/个人授权字库）。
  - 导入的字体仅保存在本机插件数据目录的 `fonts/` 下，**不会上传仓库、升级插件也不会丢失**；引擎默认开启圆润合成加粗，让细体可爱字体也能饱满清晰。
- **多槽位自动排版与双画布适配（`cutout` / `fullbleed`）**：
  - 内置 64 张表情均预调了多槽位位置、弧度与配色；收藏自定义图或导入旧版图包时，零 Token 本地视觉探测会自动区分**透明抠图**与**满幅画面**生成避让槽位，随时可在图库点「排版」微调。

---

## 🖥️ 桌面底栏与显示大小调节（推荐）

在聊天中说「打开 agy-meme 图库」，或从会话侧栏菜单打开 **「🐱 表情图库」** 即可搜索、管理与复制暗号。安装桌面底栏补丁后，还可直接从输入框旁的 🐱 按钮一键发图：

<div align="center">
  <img width="1026" height="801" alt="Library Panel" src="https://github.com/user-attachments/assets/4d5a8c34-1f24-4960-8f2b-896959a5e800" />
</div>

<br />

<div align="center">
  <img width="610" height="478" alt="Desktop Picker" src="https://github.com/user-attachments/assets/27a90b25-ef2d-470d-84f0-7a88c31822ef" />
</div>

- **实时显示大小调节 + 最近常用**：点开底栏 🐱 猫头弹窗，顶部新增 **「最近」** 分组自动记住最近用过的 12 张表情；最底部内置 **`显示大小` 滑块（`64px` – `280px`，默认 `136px`，支持一键重置）**，拖动即可实时同步缩放聊天窗口中所有 AI 贴图与用户气泡表情。
- **新版本自动检测提醒**：打开 🐱 图库时后台自动检测 GitHub Releases（24 小时缓存、离线静默不卡顿），也可随时点「检查更新」，发现新版会在顶部弹出下载横幅。

---

## 📦 收图、排版与图包分享

### ✨ 一键整板造新图包（表情包工坊）
在 🐱 图库顶部点击 **「✨ 造新图包」** 即可打开内置工坊，用任意角色立绘/宠物/OC 图快速制作整套专属表情包：
1. **双引擎提示词引子**：自由选择 **Gemini (Nano Banana 2.1 / 3)** 或 **GPT Image**（选择 Nano Banana 时会贴心提示：也可调用 AGY 内置额度免费画 4×4，但去 AI Studio 用赠金可直出 4K、Google Flow 可 0 点数直出 2K 真透明底，效果更佳）。
2. **自定义表情清单 & 三种配字路线**：预置 16 个精选表情且支持逐行随意修改替换；支持 **无字纯表情**、**一步带字出图**、以及 **两段式加字（先出无字纯图 → 再在纯图基础上加手绘贴纸字）**，一键复制提示词。
3. **自动切图去底入库**：上传生成的 `4×4`（或自定义 `N×M`）整板大图，后端自动精准切分为 `256×256` 透明 PNG（原生真透明图保留 Alpha，纯色底自动边缘去底且不伤眼部高光），直接绑定名称/关键词建为独立图包！

- **收藏单张表情**：在 🐱 图库点 **「添加表情」**，支持 PNG / JPEG / GIF / WebP（单张最大 16 MiB），自动生成 `< 15 KB` 的 `96×96` 轻量缩图并探测文字槽位；也可直接在聊天中提供本地图片路径让 AI 收藏。
- **删除个人表情**：在自定义表情下方点 **「删除」**，或在聊天中说 *“删除我收藏的『表情名』”*（内置 64 张受保护不可删除）。
- **导出 / 导入图包**：点 **「导出个人图包」** 生成 `.zip` 分享给朋友；接收方在图库点 **「导入图包」**（大于 8 MiB 时直接在聊天中提供 ZIP 路径由 AI 导入，单包最大 256 MiB / 2048 张），`agy-meme/1` 格式双向兼容可选 `layout` 排版配置。

<div align="center">
  <img width="351" height="389" alt="Collect Sticker" src="https://github.com/user-attachments/assets/b9f2380a-101f-4e23-931d-d7489ccc6dce" />
</div>

---

<details>
<summary><b>⚙️ 卸载方法与 Linux 桌面底栏高级说明（点击展开）</b></summary>

### 卸载
- **卸载插件本体**：Windows 双击 `uninstall.bat`，macOS / Linux 运行 `sh uninstall.sh`（升级与卸载均保留你的个人图库和自定义字体；数据保存在宿主插件数据目录，独立运行时使用 `~/.gemini/config/agy-meme-data`）。
- **卸载桌面底栏**：完全退出 Antigravity 后，Windows 双击 `uninstall-desktop.bat`，macOS / Linux 运行 `sh uninstall-desktop.sh`（卸载后会清除补丁状态，绝不自动复活）。

### Linux 桌面底栏与自动回补说明
- 先安装图库，完全退出 Antigravity 后运行 `sh install-desktop.sh`；系统目录需要写权限时在同一目录使用 `sudo sh install-desktop.sh`（卸载同理）。
- 可通过 `--target /path/to/installation`、`--target /path/to/app.asar` 或环境变量 `AGY_APP_ASAR` 覆盖自动探测；只读 AppImage 请先用 `--appimage-extract` 解压后再指定解压目录。
- 安装状态记录在插件数据目录的 `desktop-state.json`（sudo 安装会使用原用户身份写入）。MCP 启动时会异步执行自动回补检查：若客户端升级覆盖了补丁且组件仍兼容，Linux 用户目录及未锁定环境会自动静默回补；Windows 运行中锁定应用包时会自动拉起一次性无窗口等待进程，在客户端退出后立即自动回补并退出；Linux 系统目录无写权限时会记录提示。

</details>

---

## 🙏 致谢与开源许可

- **功能灵感与架构参考**：[yyh-001/dsh-meme](https://github.com/yyh-001/dsh-meme)
- **内置哈基米表情包来源**：[Bilibili (BV1F34G6BEVA)](https://www.bilibili.com/video/BV1F34G6BEVA)
- **Claude 表情包来源**：[Bilibili (BV1nuxQ6EEoN)](https://www.bilibili.com/video/BV1nuxQ6EEoN)
- **哈基米（Gemini）人设原案**：**zipzippipe**
- **开源字体许可（SIL OFL-1.1）**：内置字体 `assets/fonts/ResourceHanRoundedCN-Heavy.ttf` 版权归 **Cyano Hao** 与 **Adobe** 所有（保留字体名 `'Source'`），以未修改原版分发，独立遵循 **SIL Open Font License 1.1** 开源许可（详见 `assets/fonts/OFL-License.txt`）。

> 本项目代码 100% AI，0% 人类。🐱✨
