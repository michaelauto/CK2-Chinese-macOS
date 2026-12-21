# CK2 Chinese for macOS v0.2.0

适用：Apple Silicon Mac、Rosetta 2、Steam 默认目录的 CK2 3.3.5.1。

- 地图国名改用独立的 60px 楷书字库，重新排列为 4096×4096 贴图。相较 24px 界面字体，放大后保留更多笔画细节。
- 地图汉字围绕字心缩小 25%，改用深灰墨色，减弱浅色光晕。不会缩小菜单字体。
- 修复汉化准备阶段反复加载解码脚本、长时间不出现启动器的问题。

## 安装和升级

先退出游戏，保留旧版文件夹作为备份。将新版完整解压到独立目录，不要与旧版混合覆盖。游戏和汉化 MOD 需自行准备，详见 README.md。

保持 Steam 运行。未勾选其他 MOD 时双击 launcher.command；已有其他 MOD 时，在解压后的 CK2Chinese 目录运行 `./launcher.command --launcher`，保留中文预览 MOD 的勾选，不要重复勾选原始汉化包。启动日志位于 ~/Library/Logs/CK2Chinese.log。

本包未使用 Apple Developer ID 发行签名，未公证。请核对下载来源和 SHA-256；macOS 可能阻止运行。
