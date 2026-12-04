# MathType for Word - Karin Fork

## English

The [original project](https://github.com/felimet/mathtype-for-word) lets AI agents use a local tool interface (MCP) to edit MathType equations in Word and PowerPoint quietly, without taking over the mouse or keyboard. This personal fork focuses on Word: reproducing selected expressions, equations and numbering from the supplied source. It converts representations where requested while preserving the original appearance and surrounding content.

This fork's skill, plugin and MCP service are named `mathtype-for-word-karin`, allowing a separate installation from upstream. See the [installation guide](skills/mathtype-for-word-karin/references/installation-matrix.md); choose one version for each document task.

### What this fork changes

1. **Native numbering and references through MCP.** The normal render, validation and field-update tools now support continuous, chapter, section, and chapter–section numbering, such as `(1)`, `(2-1)` and `(2.3.1)`. MathType's own equation breaks, numbers and references work together, avoiding a separate hand-built list-numbering scheme. MathType still uses Word fields internally. Equation chapters/sections are independent of Word sections and heading styles; their boundaries must be specified explicitly.
2. **Preserve the original size and appearance.** Keep the source font, size, weight, slant and script/fraction hierarchy; do not automatically match body text or apply a publication style. When a size change is explicitly requested, internal Full-size formatting and actual-body-size matching remain available, with saved readback. Report differences the conversion cannot reproduce.
3. **Local edits in an existing document.** Inspect the source equation, review its mathematical content, mark only the selected OMML objects, and render editable MathType replacements in a working copy. Existing MathType objects can also be replaced locally together with their preview, dimensions and baseline. Preserve surrounding text, breaks, comments and native references wherever the selected range permits. A separate output file protects the original; the document does not need to be rebuilt from scratch.
4. **Choose inline representation by fidelity.** Prefer Word characters with true subscript/superscript formatting only when they reproduce the original. A single mathematical accented variable can require MathType: italic text `ŷ` is not a reliable substitute for an independently styled base and hat. Complex accents, scripts and two-dimensional structures use MathType when characters cannot match. Do not globally change grid or baseline settings.
5. **Preserve placement and surrounding layout.** Keep original inline/display placement, tabs, breaks, indentation, line spacing and existing numbered status. Do not add or reword lead-ins/definitions or create numbers because a formula seems important. New centered displays with right-tab numbers remain available when explicitly requested; in-place conversions insert only the object.
6. **Reproduce, rather than edit the manuscript.** Compare source and result for duplicated content, lost accents and changed scripts/fractions, then inspect the saved appearance. The skill handles expressions/equations, their numbers and reference-number tokens only. It does not provide writing advice, normalize notation, rewrite prose or correct derivations.
7. **Check the formatting route before first use.** For internal-size work, check the installed SDK, worker architecture, exported functions and actual SDK connection. Start with the verified native SDK route, avoiding the auxiliary VBA/WLL formatting route that failed on the tested machine. Report the failing stage before editing a document. This does not establish the root cause of the old VBA initialization failure.

Illustrated explanations are planned for the future. The [inline-character boundary](skills/mathtype-for-word-karin/references/inline-representation.md) explains the accent case. Detailed inputs and limits are in the [workflow](skills/mathtype-for-word-karin/references/workflow-and-schema.md) and [local-edit guide](skills/mathtype-for-word-karin/references/local-equation-edits.md).

### Credits and caution

Based on **Jia-Ming Zhou (Felimet)**'s [mathtype-for-word](https://github.com/felimet/mathtype-for-word). The original [MIT license](LICENSE) and copyright notices are retained; see the upstream README for its full introduction.

These changes were implemented **with Codex assistance** and remain experimental. **Use cautiously**, test document copies, and review both mathematical content and layout. Local tests use Windows desktop Word **16.0** and MathType **7.8.2.441** with its x86 SDK. Other installations need their own prerequisite checks. The local interface depends on installed desktop Word and MathType.

---

## 简体中文

[原项目](https://github.com/felimet/mathtype-for-word)的重要特色是让 AI 通过本地工具接口（MCP）静默编辑 Word 和 PowerPoint 中的 MathType 公式，无需接管桌面键鼠。本 fork 主要面向 Word，依据原稿复原选定的公式、表达式及其编号；按要求转换实现方式，并保留原有外观和周围内容。

本 fork 的 skill、插件及 MCP 服务统一命名为 `mathtype-for-word-karin`，可与原版分开安装。具体步骤见[安装说明](skills/mathtype-for-word-karin/references/installation-matrix.md)；每次文档任务请选择其中一个版本。

### 改动内容

1. **通过 MCP 使用 MathType 原生编号和引用。** 常规渲染、验证和字段更新接口支持连续编号、按章、按节及按章和节编号，例如 `(1)`、`(2-1)`、`(2.3.1)`，最后一种表示第 2 章第 3 节的第 1 个公式。公式章、节标记与编号、引用由 MathType 配套管理，便于多章节文档统一处理，无需另拼一套手动多级列表。MathType 底层仍使用 Word 字段；它的公式章、节独立于 Word 分节符和标题样式，需要明确指定边界。
2. **保留原稿字号与外观。** 以原稿的字体、字号、粗斜体和上下标／分式层级为准，不默认匹配正文字号，也不套用某种投稿或排版规范。明确要求调整字号时，仍可设置内部 Full（主字号）或匹配正文实际字符字号，并在保存后读回核验；无法忠实复原的差异需明确说明。
3. **在现有文档中局部修改。** 先核对原公式内容，再精确标记选定的 OMML 对象，在工作副本中生成 MathType 公式。已有 MathType 对象也可局部替换，并同步预览、尺寸和基线。在目标范围允许的情况下，保留相邻文字、软硬回车、批注及原生编号引用。另存输出用于保护原稿，不必从头重建整篇文档。
4. **按能否忠实复原选择行内实现。** 行内（inline）指与正文混排的数学内容。只有普通字符及 Word 上下标能复现原稿时，才优先使用它们；单个带帽变量也可能需要 MathType，例如不能把斜体文字 `ŷ` 默认视为“斜体基底＋独立帽号”的可靠替代。字符无法复现的重音、复杂上下标或二维结构改用 MathType，不全局调整网格或基线。
5. **保留公式位置和周围版式。** 保留原有行内／显示位置、制表位、软硬回车、缩进、行距及有无编号状态。不新增或改写引导语、符号说明，也不因判断公式重要而补编号。明确要求新建显示公式时，仍可采用居中公式、右对齐编号；现有文档的原位转换只替换公式对象。
6. **只负责复原，不负责稿件编辑。** 对照原稿检查内容重复、重音丢失、上下标或分式层级变化，再检查保存后的外观。职责限于公式／表达式、编号及引用中的号码部分，不提供写作规范提醒，不统一符号风格，不改写正文，也不替用户纠正推导。
7. **补充首次使用检查。** 处理内部字号前，检查本机 SDK、辅助进程位数、所需接口和实际连接。直接采用已验证的原生 SDK 路线，避免先走本机曾失败的旧 VBA／WLL 格式化链路，并在编辑文档前报告具体失败阶段。这不等于已查明旧宏初始化失败的根因。

（图片说明待未来加入）

行内字符的适用边界见[重音与表示方式说明](skills/mathtype-for-word-karin/references/inline-representation.md)。具体参数与限制见[工作流程](skills/mathtype-for-word-karin/references/workflow-and-schema.md)及[局部编辑说明](skills/mathtype-for-word-karin/references/local-equation-edits.md)。

### 原项目与致谢

基于 [mathtype-for-word](https://github.com/felimet/mathtype-for-word)，原作者为 **Jia-Ming Zhou（Felimet）**。保留原项目的 [MIT 许可证](LICENSE)及版权声明。原项目的完整介绍请见其 README。

### 使用提示

本 fork 的改进在 **Codex 的帮助下实现**，仍属个人实验性版本，**请谨慎使用**。建议先在文档副本上测试，并人工检查公式内容和排版。本地实测环境为 Windows 桌面版 **Word 16.0、MathType 7.8.2.441（x86 SDK）**；其他环境需先检查。使用时仍需本机安装桌面版 Word 和 MathType。
