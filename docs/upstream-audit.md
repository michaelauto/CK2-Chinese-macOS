# CK2 macOS 移植：首批源码审计

本地基线 1493b47，Plugin 最近变更 5cd19318754fa27e01bda11e5eac4eac79146b40。根目录 LICENSE 为 MIT（2018 ClansChen），复用时保留声明；不涵盖外部 MOD。

## 版本与平台
- Plugin/Plugin.vcxproj 仅列 Win32 Debug/Release。Plugin/dllmain.cpp 的 DllMain 在 DLL_PROCESS_ATTACH 读取配置和版本，调用 23 个模块的 init；这不是 Hook 数量。
- Plugin/version.cpp 的 Misc::getVersion 将 3.2 系列前缀映射为 v3_1_1，未见 3.3.5.1 分支。不能把本地 Windows 版本判断用于 Mac BuildID 7399341，也不能假设 Win32 栈、指针宽度或地址适用于 x86_64。
- Plugin/stdinc.h 与 Plugin/MainText.cpp:103–151：该路径遇到 0x10、0x11、0x12、0x13 时读取后续两字节小端值，分别不变、减 0x0F、加 0x900、加 0x8F1，取低 16 位，结果不大于 0x98F 时使用 NOT_DEF。尚未验证实际汉化资源或其他显示路径。

## 待核实
预检仅列直接 Fork，不代表分支审计完成。仍需核对各分支和 EU4 Mac 的源码与许可证，逐项审计字体、换行、地图、输入和存档等模块及其调用约束。尚无 Mac 功能兼容结论。

## 2026-12-19 分支快照与复用评估
按预检直接 Fork 清单排除 michaelauto 后，用 gh api --paginate 查询 30 个仓库的 branches，均取得结果。见 fork-branches.tsv：100 条分支记录，43 个不同提交。ancestor 表示分支顶端已在 git rev-list 1751fdf 中（含自身），共 77 条；其余 23 条 pending 仅指未在该历史中，不能据此认定均有独立改动。尚未逐一比较差异或检查二级 Fork、PR、issue。

### [AosakiReiya 的同名版本分支](https://github.com/AosakiReiya/CK2dll/tree/fb76b6569fcc8b8f39666cde7abe04cb4cd00837)
feat/3.3.5.1-x64 的 README 仅支持 Windows Steam，Plugin64/main_text_asm.asm 中四个标记及偏移与本地 CK2 主文本路径一致。分支名不足以证明该版本实测通过。未见独立 LICENSE 文件，授权范围待确认，不复制实现。

### [EU4 Mac 参考快照](https://github.com/PoXiao-zero/eu4dll_mac/tree/2d8bf60a7036630e8fab1e622d26e7f7bbe9948d)
根 LICENSE 为 MIT（2026 PoXiao-zero）。readme.md 描述 GOG EU4 1.37.5，附截图，未独立运行。

|领域|EU4 源码|CK2 评估|
|---|---|---|
|构建与入口|CMakeLists.txt、library.cpp|可参考 C++17、x86_64 共享库组织；版本检查须重写|
|编码|src/global.h、src/strConvert.cpp|不可照搬：低字节修正为 14 而非 15，SHIFT_4 为 0x8F2 而非 0x8F1。例：11 50 4E 对应 CK2 U+4E41、EU4 U+4E42|
|正文、换行、按钮、地图|src/mainText.cpp、textLayout.cpp、tooltipAndButtonText.cpp、mapText.cpp|仅参考模块划分，未验证字体结构和布局|
|输入、存档、姓名|src/input.cpp、saveFileName.cpp、localization.cpp|需分别验证；README 明示未实现姓名反转|
|平台与安装|src/memoryHelper.cpp、install.sh|不直接复用；脚本包含应用重签名，与默认不修改正式游戏的要求不符|

本轮只读取源码，未执行外部构建或安装脚本。下一步优先核对 pending 分支及实际汉化资源的编码，不能据此排除已有 Mac 移植。

## 续查：分支历史和本地资源
fork-branches.tsv 的 pending 为首次分类。23 条记录去重为 16 个提交，均已取得历史，见 fork-comparison.tsv（按 SHA 关联；提交数有重叠，不可累加）。逐个检查顶层目录均见 VS 方案与 Plugin64；在 Plugin、Plugin64、d3d9 中搜索 Darwin、Mach-O、dylib、__APPLE__、macOS、mprotect、CMake 未命中。此范围内未发现原生 Mac 实现，不等同于完整人工审计。

fb76b65 相比 ec40303 只改了 Plugin64/decorative_letter.cpp、word_order.cpp 和 d3d9 的工程、入口。其父提交合并的是 3.3.4 更新；分支名称不能作为 3.3.5.1 全功能兼容证据。

执行 python3 scripts/macos-mod-audit.py "$HOME/Documents/Paradox Interactive/Crusader Kings II/mod/ck2_chinese.zip"。只读扫描 91 个 localisation CSV，另计 6 个 .fnt。按 MainText 规则跳过载荷，四种标记依次为 1164495、145393、152125、10914 次。共 1472927 个候选序列，其中 1351801 个（91.78%）落在 U+4E00–U+9FFF，未见文件末尾截断。该统计包含注释等非显示内容，不验证跨行错误、逐字正确性、字形覆盖或渲染。未纳入附加包，未复制资源。后续应核对样本文本与字体索引。

## 字体索引静态交叉检查
同一命令现检查同名 DDS 头中的宽高及 FNT 第 0 页非空字形矩形边界。91 个 CSV 共 4145 个不同基本汉字候选。14、16、18、24 号与地图字体各覆盖 4136 个，缺同一组 9 个（亶卲嚩墯婼巿榸毾跢），合计出现 12 次。装饰字体覆盖 4084 个，缺 61 个，对应 504 次。独立提取原始 char id 数量复核，缺项并非矩形边界过滤造成。
按全量 CSV 分别对照每套字体，不代表对应界面会显示所有字符。仅支持优先尝试复用本地资源，未验证纹理像素、实际选用字体、非基本汉字、运行时渲染或再分发许可。

## Mac 字体加载与文本处理：证据分级
- 已观察：21:49 崩溃报告主线程栈包含 CK2 初始化、CPersistent::Read、CBitmapFont::InitPostRead、ParseFontFile、CReader::ReadSimpleStatement、CTextLexer::GetTok。这说明初始化期间执行了字体解析，不说明解析了哪个文件或崩溃由字体引起。
- 配置核对：去掉 # 注释后，主包 interface/fonts.gfx 有 51 项 fontname。31 项直接引用 zh-hans 系列，另 20 项使用原版存在的 crap.fnt，且各自的 fontname_gui_scaled 都能解析到中文字体别名。例如 Main_24 → vic_18 → zh-hans-16。interface/chatfonts.gfx 另外两项均指向 zh-hans-16。不能仅按别名数字推断字号。
- 静态符号分类（非调用顺序）：CGraphics::GetFont、CBitmapFont::GetFontForCurrentGuiScale 涉及字体选择；GetWidthOfString、GetHeightOfString、GetRequiredSize 涉及测量；FillVertexBuffer、RenderToScreen、RenderToTexture、Render3d 涉及绘制。仅凭名称无法确认字节解码、索引范围、缩放阈值和实际路径。
- 后续验收应分开记录默认与非默认缩放，比较 common（16）、ToolTip_Font（14）、Main_24（间接引用）三组的中英混排宽度、截断和缺字。地图需区分 tahoma_60（map）及 AnimatedMapText（14）。未运行带 MOD 的渲染测试。

## CK2 与 EU4 偏移规则的配对检查
用同一主包只读扫描 0x11、0x13，分别按 CK2 MainText 的 16 位运算和 EU4 strConvert 的逐字节修正计算，仅比较两边都在基本汉字区的 153223 次出现。对每套正文和地图字体，各有 54641 次仅 CK2 候选命中字形，0 次仅 EU4 命中；装饰字体分别为 56724 和 2 次。按出现次数计，不跨字体累加。结果支持保留 CK2 规则；字形存在不等于语义正确，未覆盖非汉字、实际显示或完整 EU4 解码器。
复查：python3 scripts/test_macos_mod_audit.py；再执行上文主包扫描命令。ck_only、eu_only 表示仅该规则命中字形的出现次数。

## Windows 初始化入口与移植依赖
按 Plugin/dllmain.cpp 中 23 个入口逐文件检查 init，去除注释后统计 result |= 子调用，共 77 处。包含选项分支，既不是运行次数，也不是实际修改位置数。下表按建议验收顺序分组，不表示 Mac 调用关系。文件名相对 Plugin，省略 .cpp。

|源码|子调用数（按列出顺序）|依赖与单独验收项|
|---|---|---|
|Font|4|字体缓冲区、初始化和容量。先确认大于 255 的字形索引能正确读取。|
|MainText、MainTextLineBreak、TextOverflow|6、7、2|解码、宽度、绘制需使用相同字符边界；验证窄框换行与省略号不拆分三字节序列。入口 TextOerflow 对应 TextOverflow。|
|ButtonAndTooltip|6|独立于正文验收按钮居中、提示框换行与缩放。|
|DecorativeLetterDialog、DecorativeLetterEndDialog、DecorativeLetterInheritDialog|2、4、4|分别验证普通、结束、继承对话框的首字符和缺字回退。|
|mapView、MapJustify、MapAdj、MapAdj2、MapAdj3|3、3、5、1、2|地图绘制、对齐及调整分开检查。MapAdj3 涉及大写转换仅为上游注释推测。|
|IME、Input|7、2|Windows SDL 消息处理不可直接移植；分别测试组合输入、提交及退格。|
|FileSave|5|区分文件名转换、枚举和读档标题；保留系统文件名校验，仅使用临时测试存档。|
|NickNameFix、NoDynastyId、issue33、issue32、DateFormat|3、1、2、3、3|昵称、家族标识、效忠文本、姓名顺序、日期属语言规则，不应默认套用日文语序。|
|Unk3、Unk5|1、1|业务语义未证实，不纳入首轮实现。|

Plugin/version.cpp 默认 DATE_FORMAT=no、NICKNAME_FORMAT=disable，分别跳过 3 和 3 处子调用。NickNameFix 的 fixL_hook 与 FileSave 的 fileNameSaftySkip_hook 调用已注释，未计入。MainText 按版本选择字体布局，不能从 Windows 旧版推断 Mac 3.3.5.1。以上只核对初始化及依赖范围，不代表逐函数审计、ABI 核实或运行时验证完成。
