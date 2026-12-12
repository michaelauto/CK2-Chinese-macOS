# CK2 macOS 移植交接补充 — P0 上游审计

## 目标
Steam 原生 macOS CK2 双字节补丁；纯补丁及 CLI 安装/卸载，不开发 GUI，不采用 Wine。优先验证 x86_64/Rosetta 2，实际架构以 file/otool 检查为准。

## 参考项目
- https://github.com/matanki-saito/CK2dll ：CK2 字符处理及游戏专用 Hook 参考。
- https://github.com/PoXiao-zero/eu4dll_mac ：同引擎 macOS 移植候选参考，重点审计 CMake、Mach-O/dylib 加载、内存保护、Hook、安装及签名流程。复用前核实许可证、固定 commit SHA、保留版权声明。不得假设 EU4 地址、ABI、结构体或编码直接兼容 CK2。

## P0.1 全部 Fork 审计（待执行）
此前公开调查未确认其他 CK2 原生 macOS 移植；完整 Fork 列表未取得，不能宣称不存在重复项目。
1. 使用 gh api --paginate 'repos/matanki-saito/CK2dll/forks?per_page=100' 获取全部公开 Fork，排除 michaelauto/CK2dll，记录分页及失败项。
2. 对每个 Fork 枚举所有分支，比较与上游共同祖先后的独立提交及文件变化，必要时检查二级 Fork、PR 和 issue。
3. 搜索 macOS、Darwin、OSX、Mach-O、dylib、dyld、Linux、ELF、CMake、Clang、Rosetta、Apple Silicon、insert_dylib、mprotect；同时人工检查无关键词的跨平台代码。
4. 区分原生补丁、Wine、翻译资源、未完成移植及无关修改。
5. 生成 UPSTREAM_AUDIT.md，记录仓库、分支、SHA、证据链接、开发方向、可复用模块、未能访问的范围。若发现同方向项目，先评估复用再决定是否独立开发。

## P0.2 EU4 Mac 源码审计
逐模块建立 CK2dll 与 eu4dll_mac 对应表：构建、加载、Hook、字符解码、UI/地图渲染、换行、输入、姓名排序、安装卸载。标记直接复用、需适配、需重写；记录源码路径和 SHA。核实目标版本、许可证及真实运行证据。

## 后续阶段
- P1：核实 CK2 Mac 游戏版本、Mach-O 架构、哈希、符号及 ABI；区分 3.3.4 与 3.3.5。
- P2：最小空载 dylib，验证启动与可恢复安装。
- P3：最小双字节显示。
- P4：UI、地图、提示框、事件文本。
- P5：验证现有汉化 MOD 编码兼容。
- P6：输入法、姓名、存档兼容。
- P7：回归测试、CLI 安装卸载、版本检测及原文件恢复。

## 验收门槛
P0 完成前不修改核心补丁代码。未完成审计或无法访问的 Fork 必须明确标注；不得将搜索无结果当成不存在的证据。所有移植结论以实际源码和本地游戏测试为准。本文件为交接补充，不替代已有设计文档。
