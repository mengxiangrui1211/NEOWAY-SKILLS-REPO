---
name: nwy-version-archive-skill
description: 通用版本归档：把编译产物全套归档到版本流转服务器（version/app/others/fota 规范目录），经 filebridge put_files 写入并回读验证。项目差异（平台/路径/命名/版本来源）由 config.yaml 配置，新项目加条目即用。用于用户说"版本归档""归档版本""提测归档""版本上传"时。
developer: mengxiangrui (mengxiangrui@neoway.com)
---

# 版本归档 Skill（通用）

把一次编译的**全套产物**按项目规范归档到版本流转服务器，供提测/客户交付取用。项目差异全部走 `config.yaml`，本文件只维护通用流程。

## 触发词

版本归档 / 归档版本 / 提测归档 / 版本上传 / 归档到版本服务器

## 前置条件

- 本地机 AICom 在线且 **filebridge** 插件运行中（需 `put_files`/`list_files`，v1.1.0+）
- **执行纪律：每一步执行完先把结果亮出来（成功/失败/关键数字），再继续下一步。**

## Step 0 环境自检：filebridge MCP（缺了自动补，禁止裸跑）

1. **检测**：`claude mcp list` 查 `aicom-filebridge` 是否 Connected（或会话工具清单有 `put_files`）。有 → 进 Step 1。
2. **未注册 → 反解网关地址**（按序）：a. 同机其他 aicom 连接器 URL 反解；b. 本机 AICom「MCP 网关」面板；c. 问用户看 AICom 设置。
3. **注册**：`claude mcp add --transport http aicom-filebridge http://<网关地址>/mcp/filebridge`
4. **验证**：Connected + `get_bridge_info` 冒烟（记住返回的「网关基址」备用）。

## Step 1 历史勘察 + 确认项目与文件清单

1. 读 `config.yaml`，按用户所指（或上下文）选定项目条目；**多个候选时问用户选哪个**。
2. **历史勘察**（用户没给版本号/清单时必做，给了也建议核对）：
   - `list_files(base_dir)` 看已有版本目录（如 N25-R04-STDOPEN_NIC-16/-20）→ **推导版本号建议**（下一个递增值；用户给过口径则以用户为准）。
   - `list_files(最近一次归档的版本目录, recursive)` → **以历史归档实况为清单基准**（放了什么、各目录结构），最可靠的清单依据，优先于静态规范表。
3. 按条目的 `version_source` 从代码核对版本串，推导版本标签（发布版 vs 临时版日期标签规则同 FOTA skill）。
4. **双源交叉验证**：服务器历史推导的版本号 与 本地代码版本串**一致 → 锁定**；不一致 → 亮出差异让用户裁决（如代码是临时戳、服务器推的是发布号）。
5. 生成 **文件清单 → 目标路径映射表**（历史基准 + 本次编译产物 + 归档规范），**必须用户确认后才动手**（版本服务器是公共区域）。

## 归档规范（通用规则 + 平台惯例）

**核心原则：全部编译产物都归档，不分用途。** 目录布局（以 config 的 `dir_name` 为根）：

| 目录 | 内容 | 命名 |
|------|------|------|
| `version\` | **full 整包**（烧录整机用）改名 | 按 config `version_file` |
| `app\` | APP 产物改名 | 按 config `app_file` |
| `others\` | **其余全部编译产物原名** | 原名不动 |
| `fota\` | 差分包（有则放） | 原名 |
| 根目录 | 通用文档可从上版本复用；版本专属文档（Guide/变更说明）等出了再放 | 原名 |

**RDA8909B 平台惯例（platform=RDA8909B 的条目适用）**：
- **双份原则**：APP 和 full 既在 `others\` 放**原名**、又在 `app\`/`version\` 放改名版——others 不要因为改名放别处就漏原名。
- `version\` 放的是 **full 整包**改名（blfota+fsroot+base 合并的烧录包），**不是裸 base**（裸 base 在 others\，FOTA 用）。两处别混。

## Step 2 上传产物到本地机

```bash
curl -F "file=@<本地编译产物路径>" "http://<AICom网关地址>/upload"
```
逐个上传（90MB 级批量没问题）。⚠️ upload 会给文件加 `fw-时间戳-` 前缀——记下返回的 id，Step 3 用 `dest_names` 还原原名。

## Step 3 put_files 归档（按目录分组调用）

```
put_files(target_dir={base_dir}\{dir_name}\version, names=[fw-full名], dest_names=[version_file 改名])
put_files(target_dir={base_dir}\{dir_name}\app,     names=[fw-app名],  dest_names=[app_file 改名])
put_files(target_dir={base_dir}\{dir_name}\others,  names=[fw-其余],   dest_names=[各原名])
```
- `dest_names` 与 `names` 等长，作用是**还原 upload 加的 fw- 前缀**
- 默认不覆盖（force=false）；重复归档需用户确认后才 `force=true`
- **共享路径经 JSON 传参用正斜杠** `//server/share/...`（反斜杠会被吞层）；目标目录不存在 put_files 会自动创建

## Step 4 回读验证

`list_files({版本目录}, recursive=true)` 核对：子目录齐（app/others/version[/fota]）、文件数与清单一致、大小/命名正确。

## Step 5 报告

每目录列出：文件名 / 大小 / SHA256 前 8 位 / 目标路径；标注与历史归档结构的一致性结论。

## 注意事项

- **归档是公共区域写入**：新建目录/覆盖文件前必须用户确认。
- 版本目录命名与 `dir_name` 模板一致；临时版/发布版的标签规则同 FOTA skill（发布版数字串、临时版取 T 戳日期段）。
- `others\` 是"全套原名"兜底位——宁多勿漏；文档类非编译产物，按 Step 1 清单走。
- 新平台/新项目若归档结构与本规范不同（config 表达不了），单独写项目专属 skill，勿硬塞 config。
