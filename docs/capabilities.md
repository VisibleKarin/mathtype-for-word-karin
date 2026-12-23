# Detailed feature and execution guide / 详细功能与执行说明

This document retains the detailed comparison with upstream 1.4.3 and the implementation history behind the v0.2.0 fork. See the [project overview](../README.md).

本文保留与原版 1.4.3 的详细对比及 v0.2.0 的技术背景。项目概览见[README](../README.md)。

## English

> **ChatGPT users: run this skill in Codex mode. Work mode is not a supported execution path and fails in the tested environment.** The failing Work chat could read the installed skill but had no local MathType MCP tools; its CLI fallback was denied when creating `Word.Application` (`0x80070005`). Reading the skill or selecting its name does not establish the MCP connection. Before first use, confirm that the current Codex chat exposes this fork's tools and that `probe_mathtype_word` succeeds. The skill must give this reminder on first use and again when tool access or Word startup fails; see [troubleshooting](../skills/mathtype-for-word-karin/references/troubleshooting.md).

The [original project](https://github.com/felimet/mathtype-for-word) lets AI agents edit MathType equations in Word and PowerPoint quietly — hidden Office automation, no mouse or keyboard takeover — and exposes that ability through a local tool interface (MCP). This personal fork focuses on Word: reproducing selected expressions, equations and numbering from the supplied source, and preserving the original appearance and surrounding content when converting representations as requested. It keeps the MCP route and also lets a host without local MCP support drive the same scripts directly from the command line; see [Two execution paths](#two-execution-paths-local-mcp-or-direct-cli-added-2026-12-18) below.

This fork's skill, plugin and MCP service are named `mathtype-for-word-karin`, allowing a separate installation from upstream. See the [installation guide](../skills/mathtype-for-word-karin/references/installation-matrix.md); choose one version for each document task.

**Required environment:** Full operation of this fork requires desktop Microsoft Word for Windows and desktop MathType installed locally (PowerPoint workflows also require Microsoft PowerPoint). Both automatic execution paths use Microsoft Office automation. WPS Office has not been adapted or validated as a host for this fork; MathType's own support for WPS Writer does not establish compatibility with the fork's automation, native numbering, cross-references or validation. WPS support is recorded in [open items](open-items.md#wps-office-host-compatibility).

### Two execution paths: local MCP or direct CLI (added 2026-12-18)

The capabilities of this fork live in the scripts under `scripts\` — the Word/PowerPoint bridge (`mathtype-word.ps1`), the batched render job runner (`mathtype_batch.py`) and the native MTEF writers (`mathtype_local.py`, `mtef_*.py`). The bundled local MCP server (`scripts/mcp_server.py`) is one entry point to them, not the capability itself: its 20 tools describe their inputs with schemas and call the same script that can be run from a terminal. Quiet operation (hidden Word/PowerPoint instances, no mouse or keyboard) belongs to the bridge scripts, not to MCP. Either route needs the host to be allowed to start the bridge and its hidden Office instances; where a host's sandbox denies that (as with ChatGPT Work mode noted above), commands fail at Office startup no matter which route is used.

| Host situation | Route | What you get |
|---|---|---|
| The host can start a local stdio MCP server (Codex, Claude Code, Claude Desktop, ...) | Install the plugin and call the 20 MCP tools | Tool schemas for host-side argument validation, structured results, background render jobs (`background: true` plus `get_mathtype_render_status`) |
| The host cannot attach local MCP — for example the Doubao desktop client checked on 2026-12-18, whose plugin protocol accepts only remote `streamable-http`/`sse` endpoints and rejects `localhost` | Copy this skill folder (together with `scripts\` and `config\`) into the host's skill directory, then follow the "If MCP is unavailable" block and the CLI mapping table in `SKILL.md` | The same operations, checks and outputs, one CLI command per tool; CLI arguments and manifest checks apply; follow the mapped commands |

Every one of the 20 tools has a CLI equivalent. The principal operations were exercised on 2026-12-18 against an installed copy of this fork: inspect, diagnose, format, donor replace, native chain, tiers A/B/C, marker render, field update, scan, validation and PowerPoint render. The user-wide configure-defaults operation was mapped but not executed in that test. Two small differences: `classify_mathtype_tex` has no subcommand and is called as `mtef_tier.classify(tex)` from Python; `background: true` becomes a detached process (for example `Start-Process python ...`) polled with `mathtype_batch.py status --output <docx>`. See the tool-to-CLI mapping table in [SKILL.md](../skills/mathtype-for-word-karin/SKILL.md) for the exact commands.

**Updating an installed copy (skill-directory route).** A copy placed in a host's skill directory does not update itself, and the host loads its skill list when a session starts. After pulling a newer commit: (1) if anything under `skills/` or `scripts/` changed, run `python scripts\package_plugin.py` to rebuild `dist/` — the repository tests check that `dist/` matches the sources; (2) copy `skills\mathtype-for-word-karin\*`, `scripts\*` and `config\defaults.json` over the installed folder again, or rerun the copy step that installed it; (3) start a new chat (or restart the client) so the updated `SKILL.md` is read; (4) confirm the installed copy matches the repository — compare file hashes, or the commit recorded in an `INSTALL-NOTE.md` kept in the installed folder. MCP hosts: reinstall or reload the plugin after pulling, then restart the session.

### What this fork changes

> **Important: the original skill includes rules for standardizing equation styles; this fork removes that standardization layer.**
>
> For an existing document, this fork instructs the AI to reproduce or convert only the selected expressions, equations and numbering according to the source. It does not normalize their styles or edit surrounding prose. If faithful reproduction is not possible, it must report the difference. Fidelity to the source does not mean correcting the source.
>
> **For newly created equations, this skill supplies no academic style standard or guarantee of formatting correctness.** Style decisions and their assessment rely on the AI model you use and the relevant skills you have installed and enabled. The rendered appearance also depends on MathType's conversion support, available fonts and Word layout. Successful conversion or structural validation does not establish compliance with a writing or typesetting standard.

The comparison below uses the original skill **1.4.3** as its baseline. Source preservation is a workflow requirement, not a guarantee of lossless conversion for every document; the detailed capabilities and limits follow the table.

| Area | Original skill | This skill |
|---|---|---|
| Style and scope | Includes consistent equation-style rules, lead-ins and symbol explanations. | Reproduce selected math and numbering; no style unification or prose editing. |
| Inline expressions | Focuses on conversion through MathType equation markers. | Prefer Word characters when faithful; use MathType when the structure requires it. |
| Numbering and references | Already uses MathType-native continuous numbering and references. | Adds chapter/section numbering options to the regular MCP interfaces. |
| Word equations (OMML) | Can scan them; the text-marking route does not directly mark OMML objects. | Adds marking of selected complete OMML objects, using reviewed TeX. |
| Existing MathType objects and size | Creates objects; lacks dedicated local replacement and internal-size tools. | Adds local replacement and internal Full-size changes with native-data readback, without clipboard use for size work. |
| Source layout | Uses independent display paragraphs and preset alignment. | Requires source-layout preservation through suitable options and local operations. |
| Clipboard use | PowerPoint equation transfers use the shared clipboard. | Word internal-size work avoids clipboard writes; PowerPoint transfers still use it. |
| Checks | Already probes Word/MathType and checks objects, numbers and references. | Adds formatting-SDK preflight and saved readback for supported local operations. |

1. **Native numbering and references through MCP.** The original already uses MathType-native continuous numbers and references. This fork extends the normal render, validation and field-update tools to common numeric chapter, section and chapter–section schemes, such as `(1)`, `(2-1)` and `(2.3.1)`. MathType's own equation breaks, numbers and references work together, avoiding a separate hand-built list-numbering scheme. MathType still uses Word fields internally. Equation chapters/sections are independent of Word sections and heading styles; their boundaries must be specified explicitly. Arbitrary starting chapter/section values and the More Breaks / Modify Break dialogs are not automated.
2. **Preserve the original size and appearance.** Keep the source font, size, weight, slant and script/fraction hierarchy; do not automatically match body text or apply a publication style. On explicit request, the internal Full (main size) can be changed or matched to actual body-text size, with saved readback. Full is changed and read back directly in native equation data without copying the equation to the clipboard; unsupported preference records stop the operation. This formatter changes Full, not every component's font or style; rendering uses MathType preferences, so the AI must compare the result with the source and report differences it cannot reproduce.
3. **Local edits in an existing document.** Inspect the source equation, review its mathematical content, mark only the selected Word equations (OMML), and render editable MathType replacements in a working copy. The AI must inspect the source structure and supply reviewed TeX; this is not a general automatic OMML-to-TeX converter. Existing MathType objects can also be replaced locally using a prepared, reviewed MathType donor, together with its preview, dimensions and baseline. Preserve surrounding text, breaks, comments and native references wherever the selected range permits. A separate output file protects the original; the document does not need to be rebuilt from scratch. This is object replacement, not general editing within an unchanged OLE object.
4. **Choose inline representation by fidelity.** Prefer Word characters with true subscript/superscript formatting only when they reproduce the original. A single mathematical accented variable can require MathType: italic text `ŷ` is not a reliable substitute for an independently styled base and hat. Complex accents, scripts and two-dimensional structures use MathType when characters cannot match. This choice is an AI workflow rule; expressions kept as Word characters use scoped text edits rather than the MathType renderer. Do not globally change grid or baseline settings.
5. **Preserve placement and surrounding layout.** Keep original inline/display placement, tabs, breaks, indentation, line spacing and existing numbered status. Do not add or reword lead-ins/definitions or create numbers because a formula seems important. New centered displays with right-tab numbers remain available when explicitly requested. For existing-document conversion, use local replacement or object-only inline insertion with `numbering: preserve` and `exact_line_spacing: keep`. The renderer otherwise defaults to simple numbering and line-spacing adjustment, and its display route rebuilds tab stops; default rendering is not automatic layout preservation.
6. **Reproduce, rather than edit the manuscript.** Compare source and result for duplicated content, lost accents and changed scripts/fractions, then inspect the saved appearance. The skill handles expressions/equations, their numbers and reference-number tokens only. It does not provide writing advice, normalize notation, rewrite prose or correct derivations. Automated checks have a narrower scope: the marker renderer checks objects and native fields; Full-size formatting compares before/saved MathML structure; local replacement checks the saved object against its reviewed donor. These do not automatically prove equivalence for arbitrary conversions, visual identity or mathematical correctness; source comparison and visual review are still required.
7. **Check the formatting route before first use.** The original already checks Word/MathType prerequisites. This fork additionally checks the installed SDK, worker architecture, exported functions and actual SDK connection before internal-size work. Start with the verified native SDK route, avoiding the auxiliary VBA/WLL formatting route that failed on the tested machine. Report the failing stage before editing a document. This does not establish the root cause of the old VBA initialization failure.

8. **Reduce clipboard interference during internal-size work.** The improved Word internal-size route does not write to the clipboard. This is not a guarantee for every MathType operation: the inherited PowerPoint equation-transfer route still uses the shared Windows clipboard and can overwrite copied content. Hidden windows do not isolate it.

### Native equation writing (added 2026-12-08)

Everything above covers a fork that could **convert, replace and re-size** equations MathType had already produced. The work of 2026-12-08 adds the opposite direction: **composing an equation from reviewed TeX**, without going through Toggle TeX and without the MathType UI, plus a static answer to "which route will work for this formula".

| Aspect | Original skill 1.4.3, and this fork before 2026-12-08 | This fork now |
|---|---|---|
| Producing a new equation | Only Toggle TeX: whatever MathType's translator cannot read is kept as red text | A native byte writer for a documented TeX subset, and multi-row blocks as one native `PILE` |
| Choosing a route | Implicit; a render that reported success was assumed to be correct | `classify_mathtype_tex` checks native-writer coverage: `A` (single row), `B` (multi-row), `C` (neither). `C` leaves established rendering and reviewed donor routes unassessed; it does not require desktop control |
| Parser safeguards | Uses MathType's TeX translator. | Native arguments stop at their token/group boundary. Unverified primes, stretch delimiters and whole-template scripts are refused before writing, rather than silently approximated. |
| Multi-row alignment | `array{rcl}` as a TeX-compatible approximation whose relation alignment is not native | One native `PILE`; one `&` per row becomes a native alignment mark at the specified position, including a second `=`. Without `&`, relation alignment is automatic; `gathered` centres the rows. Multiple marks or marks inside templates are refused. |
| Checking a saved object | Objects, markers and fields are validated; the saved equation's internals are not compared with its TeX | `diagnose_mathtype_equations` reads saved structures without Office. TeX comparison requires reviewed object selectors or a unique, exact saved TeX annotation; ambiguous matches remain unresolved. Checks supported multi-row contents, row counts and alignment marks; reports mapping coverage, comparison status, verdict and advice |
| Constructs no writer covers | Report the limitation, or take over the desktop | Where Toggle TeX supports the construct, `replace_mathtype_equation_beside` builds and checks a replacement next to the original, then removes the original and its unused parts; otherwise consider a faithful reviewed donor |
| Accents | Word characters where possible, otherwise a supervised MathType session | Seven accents (`\hat \bar \vec \tilde \dot \ddot \breve`) written as `EMBELL` records inside the character |
| Bold and roman | Manual styling; `\bm` was known to be untranslatable by Toggle TeX | Explicit styles distinguish upright bold `\mathbf{x}` from bold italic `\bm{x}` / `\boldsymbol{x}`, retain the target's bold-role font family, and verify font/weight/slant after saving. `\mathrm` keeps the roman role. |
| Tools | 15 | 20 — the five new ones are `replace_mathtype_native_math`, `replace_mathtype_native_multiline`, `replace_mathtype_equation_beside`, `classify_mathtype_tex`, `diagnose_mathtype_equations` |

Choose a route for the task: established Toggle TeX, donor replacement and faithful Word characters retain priority; native writers cover supported single-row and multi-row structures, and beside placement offers Toggle TeX replacement for existing objects. A native-writer refusal does not invalidate other routes or a correct existing result. Verify saved content and appearance; if applicable silent routes cannot preserve the source, report the limitation or request a user-created MathType donor. Tool advice never authorizes visible desktop automation. Structure checks remain advisory. Coverage and routing details are in [native-math.md](../skills/mathtype-for-word-karin/references/native-math.md), implementation evidence in [docs/native-math-implementation-261208.md](native-math-implementation-261208.md), and open gaps in [docs/open-items.md](open-items.md).

Illustrated explanations are planned for the future. The [inline-character boundary](../skills/mathtype-for-word-karin/references/inline-representation.md) explains the accent case. Detailed inputs and limits are in the [workflow](../skills/mathtype-for-word-karin/references/workflow-and-schema.md) and [local-edit guide](../skills/mathtype-for-word-karin/references/local-equation-edits.md).

### Credits and caution

Based on **Jia-Ming Zhou (Felimet)**'s [mathtype-for-word](https://github.com/felimet/mathtype-for-word). The original [MIT license](../LICENSE) and copyright notices are retained; see the upstream README for its full introduction.

These changes were implemented **with Codex assistance** and remain experimental. **Use cautiously**, test document copies, and review both mathematical content and layout. Local tests use Windows desktop Word **16.0** and MathType **7.8.2.441** with its x86 SDK. The new local replacement and internal-size tools are limited to supported inline objects in the main DOCX body; they do not cover arbitrary containers or PowerPoint size formatting. The x64 SDK route has not been live tested. Other installations need their own prerequisite checks. The local interface depends on installed desktop Word and MathType.

---

## 简体中文

> **ChatGPT 用户请注意：本 skill 必须在 Codex 模式下运行，请勿使用 Work 模式；在已测试的环境中，Work 模式执行会失败。** 失败的 Work 对话虽然能读取已安装的 skill，却没有本地 MathType MCP 工具；改走 CLI 时，在创建 `Word.Application` 的阶段就被拒绝访问（`0x80070005`）。能读到 skill 或选中其名称，不等于已经接通 MCP。首次使用前，请确认当前 Codex 对话具备本 fork 的工具，且 `probe_mathtype_word` 探测成功。skill 应在首次使用时提示这一要求，并在工具不可用或 Word 启动失败时再次提示；详见[故障排查](../skills/mathtype-for-word-karin/references/troubleshooting.md)。

[原项目](https://github.com/felimet/mathtype-for-word)的重要特色是让 AI 静默编辑 Word 和 PowerPoint 中的 MathType 公式——隐藏运行 Office，无需接管桌面键鼠——并通过本地工具接口（MCP）把这套能力提供出来。本 fork 主要面向 Word，依据原稿复原选定的公式、表达式及其编号；按要求转换实现方式，以保留原有外观和周围内容为执行目标。本 fork 保留 MCP 路线，同时允许不支持本地 MCP 的宿主直接调用同一批脚本（见下文「两种执行路径」）。

本 fork 的 skill、插件及 MCP 服务统一命名为 `mathtype-for-word-karin`，可与原版分开安装。具体步骤见[安装说明](../skills/mathtype-for-word-karin/references/installation-matrix.md)；每次文档任务请选择其中一个版本。

**运行环境要求：本 fork 的完整功能需要本机安装 Windows 桌面版 Microsoft Word 和桌面版 MathType（PowerPoint 流程另需 Microsoft PowerPoint）。** MCP 和 CLI 均依赖 Microsoft Office 自动化。WPS Office 尚未作为本 fork 的原生执行及验收环境进行适配或验证；MathType 软件自身的 WPS Writer 支持不能证明本 fork 的自动化、原生编号和交叉引用已兼容。WPS 适配已列入[开发待办](open-items.md#wps-office-host-compatibility)。

### 两种执行路径：本地 MCP 或直接 CLI（2026-12-18 新增）

本 fork 的能力本体在 `scripts\` 的脚本里——Word／PowerPoint 桥接（`mathtype-word.ps1`）、批量渲染任务器（`mathtype_batch.py`）和原生 MTEF 写入器（`mathtype_local.py`、`mtef_*.py`）。随包提供的本地 MCP 服务（`scripts/mcp_server.py`）只是其中一个入口，不是能力本身：20 个工具提供参数 schema，调用的仍是终端里能调用的同一批脚本。静默（Word／PowerPoint 隐藏运行、不接管键鼠）是桥接脚本本身的属性，不是 MCP 带来的。无论走哪条路，前提都是宿主允许启动桥接脚本及其隐藏的 Office 实例；若宿主沙箱禁止这一点（如上面提到的 ChatGPT Work 模式），两条路都会在 Office 启动阶段失败。

| 宿主情况 | 走法 | 得到什么 |
|---|---|---|
| 宿主能启动本地 stdio MCP 服务（Codex、Claude Code、Claude Desktop 等） | 安装插件，调用 20 个 MCP 工具 | 供宿主校验参数的工具 schema、结构化结果、后台渲染任务（`background: true` + `get_mathtype_render_status`） |
| 宿主接不了本地 MCP——例如 2026-12-18 查到的豆包桌面端，插件协议只接受远程 `streamable-http`／`sse` 端点并禁止 `localhost` | 把本 skill 目录（连同 `scripts\`、`config\`）拷进宿主的技能目录，按 `SKILL.md` 的「If MCP is unavailable」和 CLI 映射表执行 | 同样的操作、检查和输出，每个工具对应一条 CLI 命令；CLI 自身检查命令参数及清单，调用方式见映射表 |

20 个工具都有对应的 CLI 写法。2026-12-18 在本 fork 的安装副本上验证了主要操作：inspect、diagnose、format、donor 替换、原生链、A/B/C 三档、标记渲染、字段更新、扫描、校验和 PowerPoint 渲染。涉及用户全局设置的 configure-defaults 已映射，但该次测试未执行。两处调用差别：`classify_mathtype_tex` 没有子命令，在 Python 里调 `mtef_tier.classify(tex)`；`background: true` 改为分离进程启动（如 `Start-Process python ...`），再用 `mathtype_batch.py status --output <docx>` 轮询。具体命令见 `SKILL.md` 里的映射表。

**更新已安装的副本（技能目录方式）。** 拷进宿主技能目录的副本不会自动更新，宿主又在会话启动时加载技能列表。拉取新提交后：(1) 若改过 `skills/` 或 `scripts/`，先跑 `python scripts\package_plugin.py` 重建 `dist/`——仓库测试会检查 `dist/` 与源码一致；(2) 把 `skills\mathtype-for-word-karin\*`、`scripts\*` 和 `config\defaults.json` 重新覆盖进安装目录，或重跑当初的拷贝步骤；(3) 开一个新对话（或重启客户端），让它读到新的 `SKILL.md`；(4) 核对安装副本与仓库一致——比较文件哈希，或看安装目录里 `INSTALL-NOTE.md` 记录的提交号。走 MCP 的宿主：拉取后重装或重载插件，再重启会话。

### 改动内容

> **使用前请注意：原 skill 包含对公式样式进行统一的规则；本 fork 已移除这套统一规则。**
>
> 对于已有文档，本 fork 要求 AI 严格依据原文档复原、转换选定的公式／表达式及其编号，不主动统一样式，也不修改其它正文。无法忠实复原时，应明确报告差异。复原原稿不等于纠正原稿；原稿本身不规范，也不会因此自动规范化。
>
> **如果是新建公式，本 skill 不额外提供学术排版规范，也不保证其格式正确性。** 规范的选择和判断依赖于你使用的 AI 模型，以及已安装并启用的相关 skill；实际显示还受 MathType 转换支持、可用字体及 Word 版式影响。转换成功或结构验证通过，不代表符合某种写作、投稿或排版规范。

下表以原 skill **1.4.3** 为比较基线。“保留原稿”是工作流程要求，不是对任意文档均可自动无损转换的保证；具体功能与限制见表后的详细说明。

| 对比项 | 原 skill | 本 skill |
|---|---|---|
| 样式与职责 | 包含统一公式样式、补充引导语和符号说明的规则。 | 只复原选定的数学内容及编号，不统一样式、不编辑正文。 |
| 行内表达式 | 以 MathType 公式标记转换为主。 | 能忠实复现时优先使用 Word 字符，结构需要时使用 MathType。 |
| 编号与引用 | 已支持 MathType 原生连续编号和引用。 | 在常规 MCP 接口中增加章、节编号选项。 |
| Word 自带公式（OMML） | 可扫描；文字标记流程不能直接标记 OMML 对象。 | 新增对选定完整 OMML 对象的标记，转换需经核对的 TeX。 |
| 已有 MathType 对象与字号 | 可生成对象；没有专用的局部替换和内部字号接口。 | 新增对象局部替换、内部 Full 主字号调整及原生数据读回；字号处理不再占用剪贴板。 |
| 原稿版式 | 显示公式采用独立段落与预设对齐方式。 | 要求通过适当的保留参数和局部处理保留原布局。 |
| 剪贴板使用 | PowerPoint 公式转移使用共享剪贴板。 | Word 内部字号处理不再写入剪贴板；PowerPoint 转移仍会占用。 |
| 检查机制 | 已有 Word／MathType 探测及对象、编号、引用检查。 | 补充格式化 SDK 预检及受支持局部操作的保存后读回。 |

1. **通过 MCP 使用 MathType 原生编号和引用。** 原版已使用 MathType 原生连续编号和引用；本版在常规渲染、验证和字段更新接口中扩展了常用的数字章、节编号，支持连续、按章、按节及按章和节编号，例如 `(1)`、`(2-1)`、`(2.3.1)`，最后一种表示第 2 章第 3 节的第 1 个公式。公式章、节标记与编号、引用由 MathType 配套管理，无需另拼一套手动多级列表。MathType 底层仍使用 Word 字段；它的公式章、节独立于 Word 分节符和标题样式，需要明确指定边界。任意指定起始章／节值及“更多分隔符／修改分隔符”对话框尚未自动化。
2. **保留原稿字号与外观。** 以原稿的字体、字号、粗斜体和上下标／分式层级为准，不默认匹配正文字号，也不套用某种投稿或排版规范。明确要求调整字号时，仍可设置内部 Full（主字号）或匹配正文实际字符字号，并在保存后读回核验。主字号改动和保存后校验直接读取公式原生数据，不再复制公式到剪贴板；遇到不支持的设置记录会停止。此格式化工具只调整 Full，不会逐项克隆所有字体和样式；渲染也受 MathType 当前设置影响，因此仍需由 AI 对照原稿检查，无法忠实复原的差异需明确说明。
3. **在现有文档中局部修改。** 先核对原公式内容，再精确标记选定的 Word 自带公式（OMML），在工作副本中生成 MathType 公式。AI 需检查原公式结构并提供经核对的 TeX，程序没有实现任意 OMML 到 TeX 的全自动转换。已有 MathType 对象也可用准备好、核对过的 MathType 公式局部替换，并同步其预览、尺寸和基线。在目标范围允许的情况下，保留相邻文字、软硬回车、批注及原生编号引用。另存输出用于保护原稿，不必从头重建整篇文档；这种操作是替换对象，并非在保持原 OLE 对象身份的前提下任意修改其结构。
4. **按能否忠实复原选择行内实现。** 行内（inline）指与正文混排的数学内容。只有普通字符及 Word 上下标能复现原稿时，才优先使用它们；单个带帽变量也可能需要 MathType，例如不能把斜体文字 `ŷ` 默认视为“斜体基底＋独立帽号”的可靠替代。字符无法复现的重音、复杂上下标或二维结构改用 MathType。这是给 AI 的工作规则；保留为 Word 字符的表达式采用局部文字编辑，不经过 MathType 渲染器。不全局调整网格或基线。
5. **保留公式位置和周围版式。** 保留原有行内／显示位置、制表位、软硬回车、缩进、行距及有无编号状态。不新增或改写引导语、符号说明，也不因判断公式重要而补编号。明确要求新建显示公式时，仍可采用居中公式、右对齐编号。现有文档需选择局部替换，或仅插入公式对象，并显式设置 `numbering: preserve`、`exact_line_spacing: keep`。渲染器默认仍使用连续编号并调整行距，显示公式流程还会重设制表位；直接使用默认参数不等于自动保留原版式。
6. **只负责复原，不负责稿件编辑。** 对照原稿检查内容重复、重音丢失、上下标或分式层级变化，再检查保存后的外观。职责限于公式／表达式、编号及引用中的号码部分，不提供写作规范提醒，不统一符号风格，不改写正文，也不替用户纠正推导。自动检查的范围较窄：标记渲染检查对象和原生字段；Full 字号调整比较修改前与保存后的 MathML 结构；局部替换核对保存后的对象是否与经审查的替换公式一致。这些检查不能自动证明任意转换前后等价、外观完全一致或数学内容正确，仍需对照原稿并检查显示效果。
7. **补充首次使用检查。** 原版已检查 Word／MathType 基础依赖；本版在处理内部字号前，进一步检查本机 SDK、辅助进程位数、所需接口和实际连接。直接采用已验证的原生 SDK 路线，避免先走本机曾失败的旧 VBA／WLL 格式化链路，并在编辑文档前报告具体失败阶段。这不等于已查明旧宏初始化失败的根因。

8. **减少内部字号处理的剪贴板干扰。** 改进后的 Word 内部字号处理不再写入剪贴板，但这不代表所有 MathType 操作均已隔离。原有 PowerPoint 公式转移流程仍会使用 Windows 共享剪贴板，可能覆盖你复制的内容；隐藏窗口不能避免这种影响。

### 原生公式写入（2026-12-08 新增）

以上内容覆盖的是一个只能**转换、替换、改字号**已有 MathType 公式的 fork。2026-12-08 的工作补上了反方向：**按经核对的 TeX 自己造出一个公式**，不经过 Toggle TeX，也不打开 MathType 界面；同时把"这条公式走哪条路能成"变成可以静态回答的问题。

| 对比项 | 原 skill 1.4.3 及本 fork 在 2026-12-08 之前 | 本 fork 现在 |
|---|---|---|
| 凭空生成公式 | 只能靠 Toggle TeX：MathType 翻译不了的命令会留成红字 | 对一份有明确边界的 TeX 子集直接写原生字节；多行公式写成一份原生 `PILE` |
| 选择通道 | 隐式：渲染报告成功就默认结果正确 | `classify_mathtype_tex` 只检查原生写入器：`A`（单行）、`B`（多行）、`C`（都不接）。`C` 不否定原有转换或经核对的 donor 替换，也不要求接管桌面 |
| 解析防错 | 使用 MathType 的 TeX 翻译器 | 原生参数按单个记号或花括号组读取；未验证的 prime、伸缩括号及整模板上下标会在写入前拒绝，避免静默近似或误读。 |
| 多行对齐 | `array{rcl}` 只是 TeX 兼容的近似，关系符对齐并非原生 | 写成一份原生 `PILE`；每行一个 `&` 转为原生对齐标记，可指定第二个等号等位置。不写 `&` 时自动按关系符对齐；`gathered` 各行居中。多个标记或模板内部标记会被拒绝。 |
| 检查已存对象 | 校验对象、标记和字段，但不把已存公式的内部与它的 TeX 对照 | `diagnose_mathtype_equations` 不开 Office 读取已存结构；与 TeX 对照时，须有经核对的对象选择器或唯一且完全一致的已存 TeX 注释，歧义保持为未匹配。对支持的多行公式核对行内容、行数与对齐标记，并报告对应覆盖情况、是否实际对照、判定及建议通道 |
| 写入器不接的构造 | 报告限制，或接管桌面 | 对 Toggle TeX 能翻译的构造，`replace_mathtype_equation_beside` 在原对象旁生成并检查替换件，通过后才删原对象及其不再使用的关联部分；其它情况考虑经核对的忠实 donor |
| 重音 | 能用 Word 字符就用，否则人工进 MathType | 七种重音（`\hat \bar \vec \tilde \dot \ddot \breve`）写成字符内部的 `EMBELL` 记录 |
| 加粗与正体 | 手动设样式；已知 `\bm` 无法被 Toggle TeX 翻译 | 用显式样式区分粗直体 `\mathbf{x}` 与粗斜体 `\bm{x}`／`\boldsymbol{x}`，沿用目标公式加粗样式的字体族，保存后核对字体、粗细与斜体状态；`\mathrm` 沿用正体样式。 |
| 工具数 | 15 | 20，新增的五个是 `replace_mathtype_native_math`、`replace_mathtype_native_multiline`、`replace_mathtype_equation_beside`、`classify_mathtype_tex`、`diagnose_mathtype_equations` |

按任务选择适用路线：原有 Toggle TeX、donor 替换和忠实复原的 Word 字符仍优先；原生写入器补充支持范围内的单行及多行结构，旁置替换则用于通过 Toggle TeX 替换已有对象。新写入器拒绝某种写法，不代表其它路线不可用，也不代表已有结果有错。保存后仍须核对内容和外观；适用的静默路线无法复原时，报告限制，或请用户提供手工制作的 MathType donor。工具建议不授权接管桌面。结构诊断仍只作提示。可用范围与路线说明见 [native-math.md](../skills/mathtype-for-word-karin/references/native-math.md)，实现与实测见 [docs/native-math-implementation-261208.md](native-math-implementation-261208.md)，尚未支持的部分见 [docs/open-items.md](open-items.md)。

（图片说明待未来加入）

行内字符的适用边界见[重音与表示方式说明](../skills/mathtype-for-word-karin/references/inline-representation.md)。具体参数与限制见[工作流程](../skills/mathtype-for-word-karin/references/workflow-and-schema.md)及[局部编辑说明](../skills/mathtype-for-word-karin/references/local-equation-edits.md)。

### 原项目与致谢

基于 [mathtype-for-word](https://github.com/felimet/mathtype-for-word)，原作者为 **Jia-Ming Zhou（Felimet）**。保留原项目的 [MIT 许可证](../LICENSE)及版权声明。原项目的完整介绍请见其 README。

### 使用提示

本 fork 的改进在 **Codex 的帮助下实现**，仍属个人实验性版本，**请谨慎使用**。建议先在文档副本上测试，并人工检查公式内容和排版。本地实测环境为 Windows 桌面版 **Word 16.0、MathType 7.8.2.441（x86 SDK）**；新增局部替换与内部字号工具仅覆盖受支持的 DOCX 正文内嵌对象，不覆盖任意容器或 PowerPoint 字号调整；x64 SDK 路线尚未实机验证。其他环境需先检查。使用时仍需本机安装桌面版 Word 和 MathType。
