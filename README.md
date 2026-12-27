# MathType for Word - Karin Fork

**v0.3.2** · Based on upstream v1.4.3 · [Changelog](CHANGELOG.md) · [简体中文](#简体中文)

## English

A personal fork for AI-assisted creation and faithful reproduction of mathematical expressions, equations, numbering and references in Word. The local scripts operate MathType through hidden Office automation, keeping equations editable. PowerPoint is also supported for floating equations.

### Getting started

> **ChatGPT users must use Codex mode.** Work mode failed in the tested environment even when the installed skill was readable. The skill reminds users at first use and when execution fails. Confirm the current connection and Word readiness. [Troubleshooting](skills/mathtype-for-word-karin/references/troubleshooting.md)

Install desktop Microsoft Word and MathType on Windows (PowerPoint also requires desktop PowerPoint). WPS Office compatibility remains unverified.

- **Local MCP:** Use the `mathtype-for-word-karin` plugin and its 20 tools when the host supports a local stdio server.
- **Direct CLI:** Hosts with terminal access, such as the tested Doubao client, can call the same scripts. Copy the skill along with its runtime scripts and configuration. All 20 tools have documented CLI equivalents.

See [installation and updating](skills/mathtype-for-word-karin/references/installation-matrix.md), the [CLI mapping](skills/mathtype-for-word-karin/SKILL.md#cli-equivalents-for-hosts-without-local-mcp) and the [detailed feature guide](docs/capabilities.md). After an update, reload the plugin or copied skill and start a fresh session.

### What this fork changes

> **Upstream includes academic equation-style standardization. This fork focuses on faithfully reproducing the supplied math and its numbering.** Existing content, styles and surrounding prose are preserved within the supported scope, including source inconsistencies. For newly created equations, academic style and its correctness depend on the AI model, the user's instructions and any enabled writing skills. Review the actual rendered result.

| Area | Original skill (1.4.3) | Karin Fork (0.3.2) |
|---|---|---|
| Scope and style | Academic style guidance and standardization | Faithful reproduction and specified math edits |
| Inline expressions | Mainly MathType marker conversion | Word characters where faithful, MathType for richer structures |
| Numbering and references | Native continuous numbering | Adds chapter, section and chapter–section numbering |
| Existing equations | Equation creation and scanning | Targeted conversion of Word equations, local MathType replacement and main-size changes |
| Multi-row equations | TeX translation and array approximation | Native multi-row layout with centring, relation alignment and explicit anchors |
| Styles and symbols | MathType TeX translator | Additional native writing for supported accents, scripts and explicit bold styles |
| Verification | Objects, numbers and references | Adds SDK preflight, structural readback, alignment diagnostics, online-editor damage detection and baseline OLE fingerprint comparison |
| Clipboard | PowerPoint transfer uses the shared clipboard | Word internal-size work avoids clipboard writes. PowerPoint transfer still uses it |

1. **Native numbering and references.** Supports numbers such as `(1)`, `(2-1)` and `(2.3.1)`. MathType equation chapters and sections are specified independently of Word headings and sections, and references are managed by MathType.
2. **Faithful inline and display formatting.** Prefer ordinary Word characters with real subscripts or superscripts when they reproduce the source. Accented variables such as italic `ŷ` may require a MathType accent structure. Preserve source size, placement, spacing and numbered status.
3. **Local conversion and editing.** Convert selected Word equations (OMML) using reviewed TeX, replace existing MathType objects or explicitly change their internal Full (main size). Work on a copy while preserving surrounding paragraphs, comments and existing fields.
4. **Native equation creation.** A supported TeX subset can be written directly as native MathType objects, including multi-line derivations with one explicit alignment point per row and centred stacks. Supported accents and upright/italic bold can be represented explicitly. Use the established translator or a reviewed donor when appropriate.
5. **Verification and interference.** Preflight the native SDK for internal-size operations. Compare saved formula structures with reviewed input where supported, and inspect the visual result. The Word internal-size route avoids the shared clipboard, while PowerPoint transfers can still overwrite copied content.
6. **Online-editor damage protection.** `inspect_mathtype_equations` reports OLE fingerprints and DOCX structure counts: `INCLUDEPICTURE`-wrapped objects, `ooxWord://` targets and `LarkEquation` markers are flagged as online-editor damage, local edits refuse such a source, and an optional `baseline_path` compares a saved document with its pre-edit copy.

### Online document editors can damage MathType equations

MathType equations in a DOCX are embedded OLE objects (`Equation.DSMT4`, `word/embeddings/oleObject*.bin`). Online document editors such as Feishu/Lark Docs rewrite the DOCX on save; they may wrap those objects in `INCLUDEPICTURE` picture fields (targeting `ooxWord://...`) or convert a formula into their own OMML control (`LarkEquation`). The page may still show formulas, but the underlying MathType objects are no longer editable in MathType. This is not caused by MathType or desktop Word; it is a lossy round-trip by the online editor.

Run `inspect_mathtype_equations` before editing. If `integrity.status` is `online_editor_damage_suspected` (for example `include_picture_fields`, `ooxword_targets` or `lark_equation_markers` appear in `structure`), local mutating commands refuse that source. Restore the original or a clean backup, work on a local copy, and do not save the original again in an online editor. If you need to explain this to a user, keep it plain: “This DOCX was saved by an online document editor, which turned some editable MathType equations into picture fields or the editor's own formula format. The page may still look normal, but the MathType objects underneath were damaged. Please restore from the original or a backup and edit a local copy; do not re-save the original in the online editor.” If no original or backup is available, ask whether the user wants to try rebuilding the affected formulas from available preview images or OMML on a working copy; rebuilding is best-effort and cannot guarantee identical internal structure, fonts, sizes, numbering or references.

### Current limitations

- Local replacement and internal-size changes cover supported inline objects in the main DOCX body. Arbitrary OMML-to-TeX translation and general editing within the original OLE identity remain outside the implemented scope.
- The native writer supports a limited TeX subset. Multiple alignment points in one row and other unverified structures require a suitable existing route or reviewed donor.
- Arbitrary starting chapter/section values and PowerPoint native numbering are unavailable. PowerPoint internal-size changes are also outside the supported scope.
- Tested with Word 16.0 and MathType 7.8.2.441 (x86 SDK). The x64 SDK route and WPS Office still need live verification. See [open items](docs/open-items.md).

### Documentation

- [Detailed feature and execution guide](docs/capabilities.md) · Full upstream comparison, execution details and limitations
- [Word workflow and numbering](skills/mathtype-for-word-karin/references/workflow-and-schema.md) · [Local editing](skills/mathtype-for-word-karin/references/local-equation-edits.md) · [Inline representation](skills/mathtype-for-word-karin/references/inline-representation.md)
- [Native formula writing and diagnosis](skills/mathtype-for-word-karin/references/native-math.md) · [Implementation evidence](docs/native-math-implementation-261208.md) · [PowerPoint](skills/mathtype-for-word-karin/references/powerpoint-workflow.md)
- [Changelog](CHANGELOG.md) · [Test report](tests/TEST-REPORT.md)

### Credits and caution

Based on [mathtype-for-word](https://github.com/felimet/mathtype-for-word) by **Jia-Ming Zhou (Felimet)**, with the original [MIT license](LICENSE) and copyright notices retained. This fork uses independent version numbers. Improvements were implemented **with Codex assistance**. This is experimental software. Use cautiously, work on document copies and review the equations and layout.

---

## 简体中文

**v0.3.2** · 基于原项目 v1.4.3 · [更新记录](CHANGELOG.md)

这是一个面向 AI 的个人 fork，用于 Word 中数学表达式、公式、编号及引用的生成与忠实复原。通过本地脚本在后台操作 Office 和 MathType，生成可编辑的公式。也支持 PowerPoint 中的浮动公式。

### 使用与安装

> **ChatGPT 用户必须使用 Codex 模式。** 在已测试环境中，Work 模式即使能读取已安装的 skill，仍会执行失败。skill 在首次使用及不可用时会提醒用户。使用前请确认当前工具连接及 Word 探测结果。[故障排查](skills/mathtype-for-word-karin/references/troubleshooting.md)

需要本机安装 Windows 桌面版 Microsoft Word 和 MathType（PowerPoint 流程另需桌面版 PowerPoint）。WPS Office 尚未适配验证。

- **本地 MCP**：支持本地 stdio 服务的宿主可安装 `mathtype-for-word-karin` 插件，使用 20 个工具。
- **直接 CLI**：能够运行本地命令的宿主（如已测试的豆包）可调用同一套脚本。安装时需同时复制 skill、运行脚本和配置。20 个工具均有对应的 CLI 调用方式。

具体步骤见[安装与更新说明](skills/mathtype-for-word-karin/references/installation-matrix.md)、[CLI 对照表](skills/mathtype-for-word-karin/SKILL.md#cli-equivalents-for-hosts-without-local-mcp)和[详细功能说明](docs/capabilities.md)。更新后重新加载插件或安装副本，并开启新的会话。

### 改动内容

> **原 skill 包含对公式样式进行统一的规则，本 fork 以忠实复原原稿的数学内容及编号为目标。** 在支持范围内保留原稿内容、样式及周围正文，原稿本身的格式差异也予以保留。新建公式的学术排版规范及其正确性取决于所用 AI 模型、用户要求和启用的相关写作 skill，实际结果仍需检查。

| 对比项 | 原 skill（1.4.3） | 本 skill（0.3.2） |
|---|---|---|
| 职责与样式 | 包含学术样式规范和统一规则 | 忠实复原及指定的数学内容修改 |
| 行内表达式 | 以 MathType 标记转换为主 | 能忠实复现时优先使用 Word 字符，复杂结构使用 MathType |
| 编号与引用 | MathType 原生连续编号 | 增加按章、按节及章—节编号 |
| 已有公式 | 生成与扫描公式 | 选定 Word 公式的转换、MathType 局部替换及内部主字号调整 |
| 多行公式 | TeX 转换及 array 近似 | 原生多行，支持居中、关系符对齐及显式对齐点 |
| 样式与符号 | MathType TeX 翻译器 | 增加支持范围内的重音、上下标及显式粗体样式原生写入 |
| 检查机制 | 对象、编号及引用检查 | 增加 SDK 预检、结构读回、对齐诊断、在线编辑器损坏检测及基线 OLE 指纹对比 |
| 剪贴板 | PowerPoint 转移使用共享剪贴板 | Word 内部字号处理避免写入剪贴板，PowerPoint 转移仍会占用 |

1. **原生编号与引用。** 支持 `(1)`、`(2-1)`、`(2.3.1)` 等编号。MathType 的公式章、节独立于 Word 标题和分节，需明确指定边界。编号与文内引用由 MathType 管理。
2. **忠实复原行内与显示公式。** 普通字符及 Word 上下标能够复现原稿时优先使用。斜体 `ŷ` 等带重音的变量可能需要 MathType 中独立的重音结构。保留原字号、位置、行距及有无编号状态。
3. **局部转换和修改。** 根据经核对的 TeX 转换选定的 Word 自带公式（OMML），替换已有 MathType 对象，或按要求调整内部 Full（主字号）。在工作副本上操作，保留周围段落、批注及已有字段。
4. **原生公式写入。** 支持直接写入一定范围内的 TeX 结构，包括每行一个显式对齐点的多行推导及居中多行，并可明确区分受支持的重音、粗直体和粗斜体。也可按实际情况使用原有转换路线或经核对的替换公式（donor）。
5. **验证与减少干扰。** 内部字号操作增加 SDK 预检，并在支持范围内对照保存后的公式结构及输入，仍需查看实际外观。Word 内部字号处理避免写入共享剪贴板，PowerPoint 转移仍可能覆盖用户复制的内容。
6. **在线编辑器损坏防护。** `inspect_mathtype_equations` 报告 OLE 指纹与 DOCX 结构计数：被 `INCLUDEPICTURE` 包裹的对象、`ooxWord://` 目标及 `LarkEquation` 标记会被识别为在线编辑器损坏，本地编辑会拒绝此类源文件；可选 `baseline_path` 用于与编辑前副本对比。

### 在线文档编辑器会损坏 MathType 公式

DOCX 中的 MathType 公式是内嵌 OLE 对象（`Equation.DSMT4`、`word/embeddings/oleObject*.bin`）。飞书／Lark 文档等在线文档编辑器在保存时会重新生成 DOCX，可能把这些对象包进 `INCLUDEPICTURE` 图片域（目标为 `ooxWord://...`），或把公式改成编辑器自己的 OMML 控件（`LarkEquation`）。页面上的公式看起来仍然正常，但底层 MathType 对象已经不能在 MathType 中继续编辑。这不是 MathType 或桌面版 Word 造成的，而是在线编辑器对 DOCX 的往返转换不保真。

编辑前先调用 `inspect_mathtype_equations`。如果 `integrity.status` 为 `online_editor_damage_suspected`（例如 `structure` 中出现 `include_picture_fields`、`ooxword_targets` 或 `lark_equation_markers`），本地修改命令会拒绝这个源文件。请从原稿或干净备份恢复，在本地副本上修改，并提醒用户不要再次在在线编辑器中保存原稿。向用户解释时，可以用简明易懂的说法：“这份 DOCX 被在线文档编辑器保存过一次，编辑器把其中一些可编辑的 MathType 公式变成了图片域或它自己的公式格式。页面上公式看着还在，但底层的 MathType 对象已经受损。请用原稿或备份恢复，在本地副本上修改，不要再次在在线编辑器里保存原稿。”如果没有原稿或备份，可以询问用户是否要在工作副本上尝试从现有预览图或 OMML 重建受损公式，同时说明重建只能尽量还原内容，不保证内部结构、字体字号、编号引用完全一致。

### 目前的主要限制

- 局部替换与内部字号调整覆盖受支持的 DOCX 正文内嵌公式。任意 OMML 到 TeX 的自动转换及在保持原 OLE 对象身份时任意编辑结构仍未实现。
- 原生写入器仅覆盖一定范围的 TeX，每行多个对齐点等未验证结构需选择适用的已有路线或经核对的 donor。
- 任意起始章／节值和 PowerPoint 原生编号尚不支持，PowerPoint 内部字号调整也未实现。
- 实测环境为 Word 16.0、MathType 7.8.2.441（x86 SDK）。x64 SDK 路线与 WPS Office 尚待实机验证。[开发待办](docs/open-items.md)

### 相关文档

- [详细功能与执行说明](docs/capabilities.md#简体中文)：完整的原版对比、执行细节及限制
- [Word 工作流程与编号](skills/mathtype-for-word-karin/references/workflow-and-schema.md) · [局部编辑](skills/mathtype-for-word-karin/references/local-equation-edits.md) · [行内表达式规则](skills/mathtype-for-word-karin/references/inline-representation.md)
- [原生写入与诊断](skills/mathtype-for-word-karin/references/native-math.md) · [实现与实测记录](docs/native-math-implementation-261208.md) · [PowerPoint](skills/mathtype-for-word-karin/references/powerpoint-workflow.md)
- [更新记录](CHANGELOG.md) · [测试报告](tests/TEST-REPORT.md)

### 原作者与致谢

基于 **Jia-Ming Zhou（Felimet）** 的 [mathtype-for-word](https://github.com/felimet/mathtype-for-word)，保留原项目 [MIT 许可证](LICENSE)及版权声明。本 fork 使用独立版本号。改进在 **Codex 的帮助下实现**，仍属个人实验性版本，**请谨慎使用**。建议在文档副本上测试，并检查公式内容及排版。
