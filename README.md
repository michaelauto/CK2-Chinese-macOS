# CK2 Chinese for macOS v0.2.0

《王国风云 II》（Crusader Kings II）Steam 版的非官方中文适配工具。它让 macOS 版游戏使用现有中文 MOD，支持界面、提示、事件、中文换行及补充包中的人物和家族名称。**不需要安装 Windows DLL。**

## 运行条件

- 已测试：Apple Silicon Mac、Rosetta 2、Steam 版 CK2 **3.3.5.1**。仅支持脚本已核对的游戏构建，游戏需位于默认 Steam 库。
- 需要支持文件克隆的磁盘（如 APFS）。新格式预编译包自带 Python 和渲染组件，不需要玩家安装开发工具。源码和旧版包仍需 Python 3.9+ 和 Xcode Command Line Tools。
- 游戏和中文 MOD 需自行准备，仓库不分发游戏、译文或字体。

## 安装与启动

1. 在 Steam 创意工坊订阅下表中的 MOD（如可用），等待下载完成。工具自动读取 `~/Documents/Paradox Interactive/Crusader Kings II/mod/` 下的文件。已有对应 ZIP 就不用重复下载或解压。若订阅不可用，可自行将兼容版本的 ZIP 放到该目录。

   | 创意工坊 MOD | 本地文件 | 用途 |
   | --- | --- | --- |
   | [Chinese Language Mod for 3.x](https://steamcommunity.com/sharedfiles/filedetails/?id=3059076992) | `ck2_chinese.zip` | 必需，中文主包 |
   | [Chinese Language Supplementary Mod for 3.x](https://steamcommunity.com/sharedfiles/filedetails/?id=1596804028) | `ck2_chinese_sup.zip` | 可选，补充人物、家族和文化姓名等 |

2. 先从 Steam 启动一次原版，语言选英语，**取消勾选全部 MOD**（包括上述两包），退出游戏，保持 Steam 运行。
3. 在 [Releases](../../releases) 查找 `CK2-Chinese-macOS-arm64.zip`。解压后把整个 `CK2Chinese` 文件夹复制到 Steam 的 CK2 根目录（与 `ck2.app` 同级），不要拆分内部文件。若尚未发布新版，请按下方源码方式运行。
4. 双击 `launcher.command`。游玩时保持终端打开。每次启动仍会转换汉化数据，正常退出后清理临时副本，不覆盖原版。若启动失败，请查看 `~/Library/Logs/CK2Chinese.log`。

如需与其他 MOD 混用，在终端执行 `./launcher.command --launcher`：CK2 启动器会打开，中文预览 MOD（`CK2 Chinese Full Data Test`）已自动勾选，请保持勾选，并按需勾选其他 MOD。已订阅的中文主包和补充包无需在启动器中勾选；工具会自动读取其文件并生成中文预览 MOD。该模式已在本机验证，其他 MOD 组合仍需测试，工具会在退出时检查预览 MOD 是否仍被选中。

### 从 Steam 启动（实验性，尚未实机验证）

在 CK2 → 属性 → 通用 → 启动选项中填入以下一行，将 USERNAME 换成你的 Mac 用户目录名。保留双引号和 %command%：

```text
"/Users/USERNAME/Library/Application Support/Steam/steamapps/common/Crusader Kings II/CK2Chinese/launcher.command" %command%
```

此方案依赖 Steam 在 macOS 上支持命令替换。脚本忽略 Steam 传入的原始命令，按已核对的路径启动临时游戏副本。若仍进入原版或启动失败，请清空启动选项，改用双击。卸载时清空启动选项并移除补丁文件夹即可。

### 源码运行与打包

在仓库根目录双击 `launcher.command`，或运行 `python3 -B scripts/macos-native-menu.py --chinese --game`。源码模式每次编译渲染组件。不要将源码仓库放入游戏目录。

开发者在 Apple Silicon 上用独立的 arm64 Python 环境安装 PyInstaller 6 后运行：

```bash
bash scripts/build-macos-release.sh
```

脚本打印临时目录中的 ZIP 路径。发布前需自行处理发行签名、公证及实机验证。预编译包可在解压目录运行 `./CK2Chinese --chinese` 做离线检查。

## 验证与排错

- 仅做离线转换和字形检查：`python3 -B scripts/macos-native-menu.py --chinese`。
- 若补充包版本不匹配，或只想使用主包，在启动选项的 %command% 前插入 `--no-sup`（或在终端执行 `./launcher.command --no-sup`）。缺少补充包时自动使用主包。同理可插入 `--launcher` 打开启动器勾选其他 MOD。
- 若报告 `unknown CK2 binary`，请核对游戏版本和安装位置，不要跳过校验。
- 临时副本与原版共用设置和日志。建议新开非铁人测试局，先备份重要存档。工具不转换已有存档；旧档可能仍保留原名。含补充包的存档应保持相同的包和适配版本。
- 尚不支持任意中文输入。高清地图楷书及字距调整已通过本机游戏测试。
- 与其他 MOD 混用时，工具会把已订阅 MOD 的字体定义并入本次中文预览包，避免启动器字体注册表冲突导致闪退（例如 Theatrum Orbis Terrarum 的提示框字体）。Theatrum Orbis Terrarum 的 Foglighten 提示框改用中文 16 号字体，保留原有配色。其他自定义字体仍可能需要单独适配。

详见[测试记录](docs/feasibility-report.md)。开发者可安装 CMake 后运行：

```bash
bash scripts/check-macos-offline.sh "$HOME/Documents/Paradox Interactive/Crusader Kings II/mod/ck2_chinese.zip"
```

## 来源与许可

基于 [CK2dll](https://github.com/matanki-saito/CK2dll) 的独立 macOS 适配，保留上游 Windows 源码及 [MIT 许可](LICENSE)。上游 Windows DLL 与本工具的运行方式不同。第三方游戏和 MOD 资源的权利归各自作者所有。

### 工坊运行版（内部测试）

预转换双包、精简版构建与验证步骤见 [工坊说明](docs/WORKSHOP.md)。尚未发布，不影响上述旧版流程。
