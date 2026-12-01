<p align="center">
  <img src="assets/banner.svg" alt="NEOWAY SKILLS REPO" width="100%">
</p>

# Neoway 标准模组团队技能仓库

Neoway 标准模组项目团队技能包分发仓库，由 mengxiangrui 发布维护。
团队同事推荐通过 AICom 一键安装；其他 Agent 工具（Claude Code / Trae / Cursor 等）可按手动方式安装。

## 技能列表

<!-- SKILLS:BEGIN 由 AICom 发布时自动更新，勿手工编辑 -->
| 技能包 | 版本 | 说明 | 更新时间 |
| --- | --- | --- | --- |
| nwy-version-archive-skill | v1.0.0 | 通用版本归档：把编译产物全套归档到版本流转服务器（version/app/others/fota 规范目录），经 filebridge put_files 写入并回读验证。项目差异（平台/路径/命名/版本来源）由 config.yaml 配置，新项目加条目即用。用于用户说"版本归档""归档版本""提测归档""版本上传"时。 | 2026/12/1 |
| nwy-rda8909b-fota-creator-skill | v1.0.1 | RDA8909B 平台 FOTA 差分包制作：从版本服务器取旧固件、配编译新固件、make_fota.py 生成差分升级包(.pack)，含选源规则（full 禁入/裸底版本）、临时版日期标签、正反向归档与 filebridge 取件桥自检注册。用于用户要求"做fota""制作fota包""差分包""升级包"时。 | 2026/11/30 |
| nwy-ec626-build-skill | v1.0.0 | EC626 平台编译工具，支持固件、Bootloader、清理产物、Unilog 预解析的交互式编译，自动处理 build_nwy.bat 全部菜单项（数字选项目 / B / U / C / E）并弹出实时日志窗口，编译结束后自动终止 bat 进程树防止菜单死循环。项目列表每次运行时从当前分支 nwy_project/ 目录实时枚举，不维护任何静态项目清单（EC626 仓库多分支并存，写死的清单在别的分支必然失效），切换分支或新增项目目录后自动识别。用于用户要求"编译""构建""build" EC626/N306 项目时。 | 2026/10/19 |
| nwy-git-commit-skill | v1.0.0 | 本公司 Git 代码提交入库流程（Gerrit）：git status 确认改动 → 展示拟 add 文件清单等用户确认 → git add → 按公司模板组织提交信息等用户确认 → git commit -F（绕开弹框）→ 用户确认后 git push origin HEAD:refs/for/<当前分支>。当用户说"提交""代码入库""入库""push""push gerrit""提交代码""推代码""推到 gerrit"，或明确授权提交时使用。编译副产物与本次功能无关的修改默认不 add。 | 2026/10/19 |
| nwy-feishu-ticket-flow-skill | v1.0.0 | 飞书项目单子流转收口：开发+验证完成后把缺陷单从 Open 链式流转到回归（Open→Fixed→Regression 两跳走完），补全必填表单、关联回归版本、填写必填角色。单子正常起点是 Open；已在 Fixed 的单子则只走 Fixed→Regression 一跳。兼顾需求单/ITR（节点流）的节点确认流转。当用户说"流转单子""走单""提测""单子收口""流转到回归""单子流转"时使用。不负责代码修复/编译（走 nwy-ec626-build-skill）/提交（走 nwy-git-commit-skill），也不负责回归通过后的关闭。 | 2026/10/19 |
| nwy-ec-fota-create-skill | v1.0.0 | 移芯 EC 系列模组 FOTA 差分包打包，支持 EC616/EC618/EC626/EC626E/EC716/EC718/QCX 全系平台（config 内置）。当用户要求"做 fota 包 / 打差分包 / 差分 / 生成升级包 / 回退包 / 004-005.par / 版本升级包 / delta 包"或提到 FotaToolkit / EC626 / binpkg / Eigencomm 打包等时使用。基于 FotaToolkit.exe CLI（工具已内置在 skill 的 tool/ 目录，自包含可迁移），一次产出正向升级包与反向回退包并自动校验。不涉及 GUI 操作、串口烧录和云端 FOTA。 | 2026/10/11 |
| skill-creator | v1.0.0 | Creates new Claude Code skills following repository conventions with proper structure, frontmatter, workflows, code examples, and reference files. Use when users request "create a skill", "new skill", "generate skill", or "add skill to collection". | 2026/9/28 |
| mermaid-diagram-generator | v1.0.0 | Creates Mermaid diagrams for flowcharts, sequence diagrams, ERDs, and architecture visualizations in markdown. Use when users request "Mermaid diagram", "flowchart", "sequence diagram", "ERD diagram", or "architecture diagram". | 2026/9/28 |
| nwy-requirements-analysis-skill | v1.0.0 | 查询飞书项目（Meegle/Lark Project）工作项，并可继续做需求分析与当前仓库源码定位。用户提到"查一下 XXX 单号""飞书项目单""meegle 单子""飞书需求单"时查详情，查完询问是否继续需求开发分析；说"分析这个需求单""需求分析""这个单子要改哪些代码""结合代码分析需求""定位改动点"时直接进入分析：需求拆解（功能点/影响范围/验收点/疑点）→ 当前工作仓库内通用源码检索 → 输出候选代码改动点与调用链，并把分析报告落盘为 docs/ 下的 nwy-<序号>-<自动生成名>.md。自动发现 project_key 一次命中；代码分析不写死任何仓库路径。 | 2026/9/28 |
| nwy-rda8909b-flash-skill | v1.0.0 | 规范 RDA 8909B / Neoway N25 固件烧录流程。通过 aicom-RDA-8909B-flasher MCP 连接器驱动本地 fpupgrade.exe 时，强制"先询问端口与固件→写入配置→一键全自动闭环→监控至会话复位 idle"，防止模型随心所欲调用工具。触发词：烧录、flash、升级。 | 2026/9/28 |
| nwy-rda8909b-build-skill | v1.0.0 | RDA8909B 平台编译工具，支持底层固件和上层APP的交互式编译，自动处理菜单选择并弹出实时日志窗口。当前适配 N25-EU-BZ（标准项目）和 N25-EU-NIC 项目，其他项目可扩展。用于用户要求"编译""构建""build"项目时。 | 2026/9/28 |

> 本表由 AICom 发布技能时自动更新（发布即刷新，请勿手工编辑本区块）；维护者发布入口见下文「发布 / 更新」。
<!-- SKILLS:END -->
## 方式一：AICom 内安装（推荐）

1. 打开 AICom → Skills 管理 → 「团队仓库」tab
2. 首次使用点「配置技能仓库」，填入：`mengxiangrui1211/NEOWAY-SKILLS-REPO`
3. 列表按包显示「未安装 / 已安装 / 可更新」状态，点「安装」即自动下载解压到本机技能目录

安装后：AICom 内经 MCP 工具 `skill_read` 在线读取，「我的技能包」页可见。

## 方式二：手动安装到其他 Agent 工具

1. 从 [Releases](https://github.com/mengxiangrui1211/NEOWAY-SKILLS-REPO/releases) 下载对应技能包 zip（`skills-index.json` 中每个技能也有 asset 直链）
2. 解压后把 `<技能包名>/` 整个文件夹放入你的技能目录，目录名保持不变：
   - Claude Code：`~/.claude/skills/`
   - 其他工具（Trae / Cursor 等 VSCode 扩展类 Agent）：`.agents/skills/` 或各自的技能 / 知识目录
3. 确认 `<技能包名>/SKILL.md` 存在，之后按 SKILL.md 中的说明使用

Claude Code 也可走插件市场方式（本仓库已维护 `.claude-plugin/marketplace.json`）：

```
claude plugin marketplace add mengxiangrui1211/NEOWAY-SKILLS-REPO
claude plugin install <技能包名>@NEOWAY-SKILLS-REPO
```

## 目录结构

```
plugins/<技能包>/skills/<技能包>/    # 技能包源文件（SKILL.md、config.yaml、scripts/ 等）
plugins/<技能包>/.claude-plugin/    # plugin 清单（plugin.json）
.claude-plugin/marketplace.json    # Claude Code marketplace 索引
skills-index.json                  # AICom 团队仓库索引（版本 + zip 资产直链）
```

每个技能包同时发布一个 Release（tag 形如 `<技能包>-v<版本>`），zip 内为单层 `<技能包>/` 目录，解压即用。

## 发布 / 更新（维护者）

1. 修改技能包内容，把包内 `skill.json` 的 `version` 提升（如 1.0.0 → 1.0.1）
2. AICom → Skills 管理 → 我的技能包 → 选包点「发布」，目标仓库填 `mengxiangrui1211/NEOWAY-SKILLS-REPO`
3. 发布流程自动完成：打包 zip → 创建 Release → 同步目录树 → 更新 `skills-index.json` 与上方 README 技能列表

注意：同一版本不能重复发布（release tag 冲突闸），发布报「版本号未升级 / Release 已存在」时先提升版本号。
