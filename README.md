# CK2 Chinese for macOS

《王国风云 II》（Crusader Kings II）Steam 版的非官方中文适配工具。它让 macOS 版游戏使用现有中文 MOD，支持界面、提示、事件、中文换行及补充包中的人物和家族名称。**不需要安装 Windows DLL。**

## 运行条件

- 已测试：Apple Silicon Mac、Rosetta 2、Steam 版 CK2 **3.3.5.1**。仅支持脚本已核对的游戏构建，游戏需位于默认 Steam 库。
- 需要 Python 3.9 或更高版本、Xcode Command Line Tools（可运行 `xcode-select --install` 安装）和支持文件克隆的磁盘（如 APFS）。
- 需自行准备游戏和中文 MOD。发布包不含游戏、汉化译文或字体资源。

## 快速开始

1. 从 [Releases](../../releases) 下载以 `CK2-Chinese-macOS-` 开头的 ZIP 并解压。不要把工具放进游戏目录。
2. 把下列 MOD 压缩包放到 `~/Documents/Paradox Interactive/Crusader Kings II/mod/`，**不解压**：

   | 文件 | 用途 |
   | --- | --- |
   | `ck2_chinese.zip` | 必需，中文主包 |
   | `ck2_chinese_sup.zip` | 可选，自动合并已核对版本的历史人物、家族和文化姓名等数据 |

3. 启动 Steam，关闭 CK2，取消启动器中所有 MOD 的勾选，包括这两个包。游戏语言选英语，主包使用英文列显示中文。
4. 在终端输入 `cd `（末尾留一个空格），将解压后的文件夹拖入终端并回车。然后执行：

   ```bash
   python3 -B scripts/macos-native-menu.py --chinese --game
   ```

运行时会编译本地渲染组件、建立临时游戏副本和临时 MOD。**游玩时保持终端打开**，正常退出游戏后脚本会清理临时文件。每次游玩都使用上面的命令，直接从 Steam 启动不会加载此适配。

## 验证与排错

- 仅做离线转换和字形检查：`python3 -B scripts/macos-native-menu.py --chinese`。
- 若补充包版本不匹配，或只想使用主包，在命令末尾加 `--no-sup`。缺少补充包时自动使用主包。
- 若报告 `unknown CK2 binary`，请核对游戏版本和安装位置，不要跳过校验。
- 临时副本与原版共用设置和日志。建议新开非铁人测试局，先备份重要存档。工具不转换已有存档；旧档可能仍保留原名。含补充包的存档应保持相同的包和适配版本。
- 尚不支持任意中文输入；未验证与其他 MOD 混用。最新中文间隔修正已通过离线回归，尚未实机复测。

详见[测试记录](docs/feasibility-report.md)。开发者可安装 CMake 后运行：

```bash
bash scripts/check-macos-offline.sh "$HOME/Documents/Paradox Interactive/Crusader Kings II/mod/ck2_chinese.zip"
```

## 来源与许可

基于 [CK2dll](https://github.com/matanki-saito/CK2dll) 的独立 macOS 适配，保留上游 Windows 源码及 [MIT 许可](LICENSE)。上游 Windows DLL 与本工具的运行方式不同。第三方游戏和 MOD 资源的权利归各自作者所有。
