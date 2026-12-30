## 🔧 agy-meme v1.0.1 兼容性与体验修复版

感谢社区贡献者 @wayileina114-bit 提供的详尽排查与建议！本次 `v1.0.1` 补丁修复以下问题：

- **兼容 AGY Market 市场隔离安装目录（Closes #5）**：
  - 桌面端收藏库读取补丁（`reader.js`）现在除了标准 `plugin_data/agy-meme/` 外，会自动扫描 `plugin_data/*--agy-meme/`（如 `aster-sirius-gemigemi--agy-meme`）隔离数据目录，按最近修改时间择优读取；
  - 放宽 `desktop-stickers.css` 路径选择器前缀匹配规则，兼容带命名空间前缀的隔离路径。
- **隐藏/禁用图包同步到底栏 🐱 选图弹窗（Closes #6）**：
  - 底栏 🐱 选图弹窗（含「最近」分组）现实时同步 `settings.json` 中的 `disabled_packs`，隐藏内置图包或任意自定义图包后立即生效；
  - **历史聊天气泡保护**：分离选图列表与气泡渲染查找表（`byName`），隐藏图包不会导致历史消息中已发送的 `:暗号:` 退回纯文字；
  - **无缝升级桌面补丁**：`scripts/desktop.py` 升级为 `AGY_MEME_COLLECTION_READER_V2` 起止哨兵结构，可直接平滑覆盖升级旧版 `V1` 补丁而无冲突；
  - **侧栏分类下拉框净化**：`panel.html` 分类筛选下拉框现仅显示当前图包 / 已启用图包的分类。

---

> 📦 **下载与安装**：下载下方 `agy-meme-v1.0.1.zip` 解压后，先运行 `install.bat`（或 `sh install.sh`），完全退出 Antigravity 后再运行 `install-desktop.bat`（或 `sh install-desktop.sh`）即可平滑升级。
