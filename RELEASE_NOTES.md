## 🔧 agy-meme v1.0.2 内置 Claude 图包底栏同步修复

- **内置 · Claude (64) 完整接入桌面底栏 🐱 选图器与用户气泡**：
  - `reader.js` 现会自动读取插件目录（含 AGY Market 隔离目录 `*--agy-meme`）下的 `assets/claude/manifest.json` 与对应图标，并与 `settings.json` 中的 `enable_claude_pack` 开关实时联动；
  - 开启「内置 · Claude」后，无需手动导入，底栏 🐱 选图弹窗、用户发送气泡与 AI 侧栏四端同步显示；关闭后从选图弹窗隐藏且保留历史气泡渲染；
  - 同步扩展 `desktop-stickers.css` 路径规则至 `agy-meme/assets/`，全面覆盖内置哈基米与内置 Claude 资产。

---

> 📦 **下载与安装**：下载下方 `agy-meme-v1.0.2.zip` 解压后，先运行 `install.bat`（或 `sh install.sh`），完全退出 Antigravity 后再运行 `install-desktop.bat`（或 `sh install-desktop.sh`）即可平滑升级。
