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

## 界面缩放：配置证据与待验证项
本机 settings.txt 保存 gui_scale=1.500000、gui_scale_font_replacement=1.010000。当前值高于配置阈值，但无法单凭配置证明运行时选择。未修改设置。

主包 interface/fonts.gfx 去除注释后有 51 项，其中 35 项声明 fontname_gui_scaled（20 项基础值为 crap，另外 15 项已有中文基础字体），缩放目标均解析到 zh-hans-16。31 项直接引用与 35 项缩放配置存在交集，不能相加。

|别名|基础值|缩放替代目标|
|---|---|---|
|ToolTip_Font|zh-hans-14|vic_18 → zh-hans-16|
|common|zh-hans-16|vic_18 → zh-hans-16|
|Main_24|crap|vic_18 → zh-hans-16|
|AnimatedMapText|zh-hans-14|无显式替代|
|tahoma_60|zh-hans-map|无显式替代|

后续在可恢复的测试环境对比 1.0 与 1.5，保持分辨率、文本和窗口模式一致。优先验证 ToolTip_Font，用 common 作对照；截图只能反映外观，确认具体字体还需要实际选用记录。尚未执行缩放切换或汉化渲染测试。

## 离线双架构对照（阶段 1）
在仓库根目录运行（Apple Silicon、Rosetta、CMake 3.20+、Apple Clang、Python 3.9+）：

```bash
bash scripts/check-macos-offline.sh "$HOME/Documents/Paradox Interactive/Crusader Kings II/mod/ck2_chinese.zip"
```

不传参数仅执行合成用例。脚本构建临时通用可执行文件，再分别运行两个架构切片。工具仅读取指定压缩包，不启动游戏，不安装补丁。

实测 Python 6 项通过；C++ 解码、边界、字体、宽度截断 4 组在 arm64 和 x86_64 均通过。两架构分别对照 Python：91 个 CSV 逐文件基本汉字频次一致（1351801 次），6 份单页文本字体逐 ID 的 xadvance 一致（43782 条，跨字号不去重）。复核游戏可执行文件 SHA256 与基线相同。

**离线对照通过，游戏内兼容性尚未通过验收。** 两种实现共享协议假设，不证明译文语义正确。宽度测试只计算不拆分字符的前缀，遇到硬换行停止，不模拟字距、控制标记或完整自动排版。尚未验证真实游戏加载、回滚或中文显示。

## 安装基线复核
21:54 的 setup.log 初始化头明确记录 Version: 3.3.5.1 (SOHY)。本次只读预检与本机 x86_64、AppID 203770、BuildID 7399341、前述 SHA256 全部匹配。日志为历史记录，不能证明本次启动或 dylib 加载。

单独复测：python3 scripts/macos_baseline.py "$CK2_BINARY"；可用 --log 指定 setup.log。0 表示与记录相符，1 表示字段缺失、重复或值不匹配，2 表示无法取得证据。传入空日志实测返回 1。macos-preflight.sh 将非零状态计入警告，其他只读诊断继续执行。
新增 4 项基线测试，与原 6 项 Python、双架构 4 组 C++、主包对照和独立探针复测均通过。未对真实游戏进程执行加载测试。

## 2026-12-19 22:12:52 实机诊断库加载
基线 c220c4c，Steam 已运行，启动前无 ck2 进程。使用 Apple Clang 将 macos/probe/probe.cpp 构建为临时 x86_64 动态库，从 Steam 游戏安装目录直接启动 ck2.app 内的可执行文件，仅为该次启动设置诊断库。未从 Steam 界面点击启动，不排除 CK2 自带启动器。

- 启动进程 PID 65349，与诊断库构造函数输出 CK2_PROBE_LOADED pid=65349 一致。约 23 秒时 ps 核对可执行文件，lsof 核对同一 PID 映射了临时库。
- 新 system.log 到达 Done creating device。error.log 同时记录分辨率调整和 Missing Version，不能据此判定存档损坏。启动后复核可执行文件 SHA256 与基线相同。
- 本结果只证明直接启动时真实 ck2 进程加载了诊断库，不证明已进入主菜单、后续进程继承、中文渲染或可恢复 Hook。探针仅向标准错误输出 PID。
