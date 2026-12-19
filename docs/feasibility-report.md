# CK2 macOS 可行性记录（2026-12-19，阶段性）

- 基线：1493b47，macOS 27.0.1 (26A434)，arm64，Apple clang 21.0.0。
- 用户运行的 preflight.log（13:28:51 UTC）：游戏为未签名的 x86_64 Mach-O，SHA256 为 d7674207d5698dae32c7e1d545192124f1aff33ca3d79d9384e940331039386f。
- T16–T19：独立 x86_64 测试程序首次仅输出 MAIN，加载探针后依次输出 DYLIB_LOADED、MAIN。仅证明本机能运行该测试程序。
- T32 初次未找到清单：从 MacOS 目录向上四层只到 common。修正为五层后重跑符号脚本，确认 Steam AppID 203770、BuildID 7399341。lipo -archs 确认仅 x86_64。Bundle 版本为空，用户提供版本 3.3.5.1，尚未在主菜单核实。
- 复测：在仓库根目录执行 bash scripts/macos-symbols.sh "$CK2_BINARY" "$(mktemp -d)"，其中 CK2_BINARY 为游戏可执行文件绝对路径。

**暂不进入功能移植。** P0 分支及源码审计未完成；用户确认无模组正常退出及重复启动成功。真实游戏加载、ABI、可恢复 Hook 和回滚均未验证。

## 21:49 启动失败
启动器可打开，点击开始后 CK2 崩溃。系统报告显示 CoreAudio I/O 线程 SIGBUS；settings.txt 的 last_mods 列出五个模组，日志另有肖像文件解析错误。原因未定，不能视作无模组基线。用户确认启动器未勾选模组；last_mods 不能证明本次实际加载。

## 21:52 无模组启动成功
用户确认启动器未勾选任何 MOD，可以进入游戏。settings.txt 未见 last_mods，setup.log 已记录 Scripted Effects Loaded。单次成功不能确定此前崩溃原因。

用户确认无模组重复启动及退出正常，每次启动出现 macOS 按键接收权限提示。未更改系统权限。
