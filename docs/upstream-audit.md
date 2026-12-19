# CK2 macOS 移植：首批源码审计

本地基线 1493b47，Plugin 最近变更 5cd19318754fa27e01bda11e5eac4eac79146b40。根目录 LICENSE 为 MIT（2018 ClansChen），复用时保留声明；不涵盖外部 MOD。

## 版本与平台
- Plugin/Plugin.vcxproj 仅列 Win32 Debug/Release。Plugin/dllmain.cpp 的 DllMain 在 DLL_PROCESS_ATTACH 读取配置和版本，调用 23 个模块的 init；这不是 Hook 数量。
- Plugin/version.cpp 的 Misc::getVersion 将 3.2 系列前缀映射为 v3_1_1，未见 3.3.5.1 分支。不能把本地 Windows 版本判断用于 Mac BuildID 7399341，也不能假设 Win32 栈、指针宽度或地址适用于 x86_64。
- Plugin/stdinc.h 与 Plugin/MainText.cpp:103–151：该路径遇到 0x10、0x11、0x12、0x13 时读取后续两字节小端值，分别不变、减 0x0F、加 0x900、加 0x8F1，取低 16 位，结果不大于 0x98F 时使用 NOT_DEF。尚未验证实际汉化资源或其他显示路径。

## 待核实
预检仅列直接 Fork，不代表分支审计完成。仍需核对各分支和 EU4 Mac 的源码与许可证，逐项审计字体、换行、地图、输入和存档等模块及其调用约束。尚无 Mac 功能兼容结论。
