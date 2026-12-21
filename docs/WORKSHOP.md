# macOS 工坊运行补丁（内部测试，尚未发布）

Apple Silicon、Rosetta、Python 3.9+、Steam 默认游戏目录。此精简版不含汉化资源、转换器或 Python 解释器。
默认读取 ~/Documents/Paradox Interactive/Crusader Kings II/mod/ 下的：

- ck2zh_mac_core.zip（必需）：基础译文、界面、字体和完整码表。
- ck2zh_mac_supplement.zip（可选）：170 个名称脚本，必须与主包版本配套。

不是旧版 ck2_chinese.zip。请勿将旧包改名。保持 Steam 运行，原版语言设为英语。
解压精简版后双击 launcher.command；源码版使用 ./launcher.command --workshop。
默认要求上次未勾选其他 MOD。混用时加 --launcher，在启动器保留 CK2 Chinese macOS，
不要再勾选两个数据包、旧汉化包或其他汉化预览。仅主包加 --no-sup。
脚本每次校验并解压到临时 MOD，不重新转换译文，但会重排地图字库并生成高清贴图。退出后临时目录删除。
版本号和内容摘要用于检测错配，不证明作者身份。请只使用可信来源。
日志：~/Library/Logs/CK2Chinese.log。

## 维护者

在源码根目录运行 python3 -B scripts/workshop_draft.py .workshop-review，
需本机原版游戏、旧主包和补充包、Xcode 命令行工具。输出目录须不存在。
仅使用其中两个 ZIP 测试，不能直接用未带版本信息的目录。不要提交或公开审核产物。

- python3 -B scripts/macos-native-menu.py --review：离线检查；加 --no-sup 测单包。
- ./launcher.command --review --launcher：本地模拟订阅测试。
- bash scripts/build-workshop-runtime.sh：在临时目录生成独立运行包。
- bash scripts/build-macos-release.sh：原有本地转换版，保持不变。

发布前确认译文、字体及系统补字、图片和游戏脚本的再分发权限及署名；
验证真实工坊的归档文件名、目录、描述符、依赖、更新和退订。
目前只验证本地格式，不承诺 Steam 重新打包后仍能识别。

## 分包内容与来源

- 运行补丁只包含启动脚本、运行组件、说明和许可，不包含译文或游戏数据。
- 主包包含转换后的译文、字体、界面文件、图片及 contributors.txt。主包及补充包译文的来源与改动见 [MOD 署名](MOD-CREDITS.md)。项目维护者提供的两包译文许可信息为 CC BY-NC-SA 4.0；公开分发前核对原作者、来源、许可范围及改动说明。此信息不代表字体和图片同样适用该许可。
- 补充包由 scripts/ck2_names.py 读取本机 CK2 文件并替换名称生成，包含 170 个完整脚本（如 history/characters、common/dynasties），并非仅含名称对照表。
- 本地审核数据与分发归档不纳入源码提交。玩家安装说明见 WORKSHOP-INSTALL.txt。
