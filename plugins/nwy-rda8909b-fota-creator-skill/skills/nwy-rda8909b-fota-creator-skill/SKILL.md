---
name: nwy-rda8909b-fota-creator-skill
description: RDA8909B 平台 FOTA 差分包制作：从版本服务器取旧固件、配编译新固件、make_fota.py 生成差分升级包(.pack)，含选源规则（full 禁入/裸底版本）、临时版日期标签、正反向归档与 filebridge 取件桥自检注册。用于用户要求"做fota""制作fota包""差分包""升级包"时。
developer: mengxiangrui (mengxiangrui@neoway.com)
---

# RDA8909B 平台 FOTA 差分包制作 Skill

制作 N25-EU-NIC 的 FOTA 差分升级包(.pack)：从版本服务器取旧固件 → 配新固件 → make_fota.py 制包 → 报告。产出供 FOTA 升级测试/交付客户。

## 触发词

做fota / 制作fota包 / 生成fota包 / 打fota / 差分包 / 升级包 / FOTA pack

## 前置条件

- 本地机 AICom 在线且 **filebridge** 插件运行中（网关地址各机器不同，获取方式见「环境适配」）
  （`claude mcp list` 里 `aicom-filebridge` 应为 Connected；工具为 `list_files`/`fetch_files`/`get_bridge_info`）
- 工具链与制包引擎在本 skill 的 `scripts\` 下（自包含）：
  - `scripts\fota_creator_v1.0-11\fota\`（含 fota_creator2.exe，附官方 FOTA 制作指导手册 docx）
  - `scripts\make_fota.py`
- **执行纪律：每一步执行完先把结果亮出来（成功/失败/关键数字），再继续下一步。**

## Step 0 环境自检：filebridge MCP（缺了自动补，禁止裸跑）

本 skill 的取件能力全靠 **filebridge** MCP（AICom 网关托管的插件，工具 `get_bridge_info`/`list_files`/`fetch_files`）。开工前先自检：
1. **检测**：`claude mcp list` 查 `aicom-filebridge` 是否存在且 Connected（或会话工具清单里有 `list_files`/`fetch_files`）。有 → 直接进 Step 1。
2. **未注册 → 反解网关地址**（按序，命中即停）：
   - a. 同机其他 aicom 连接器 URL 反解：`claude mcp list` 里任一 `http://<IP>:<端口>/mcp/...` 行提取 IP:端口（flash-skill 的 `scripts/find_mcp_ip.py` 可复用）
   - b. 本机 AICom「MCP 网关」面板 / filebridge 插件详情的接入端点 URL
   - c. 兜底问用户：在本机 AICom 设置里看网关地址（或 cmd 跑 `ipconfig` 报 IPv4）
3. **注册**：`claude mcp add --transport http aicom-filebridge http://<网关地址>/mcp/filebridge`
4. **验证**：`claude mcp list` 显示 Connected；随后调一次 `get_bridge_info` 冒烟并记住它返回的「网关基址」——**注册成功后地址即随用随取**（后续 curl 直接用返回值自带命令，无需手填）。

## 选源规则（硬规则，禁止违反）

| 用途 | 文件 | 位置规律 |
|------|------|---------|
| **FOTA 底版本源** | 裸底版本 `8909b_dualmode_modem_*_flash.lod`（可带版本前缀如 `016-8909b_...`） | 旧版在版本服务器 `others\` 下递归找；新版在编译产物 `hex\...\` 下 |
| **FOTA APP 源（旧版）** | `<版本目录>\app\` 下的 `N25-R04-STDOPEN_NIC_APP-XX.lod` | 固定位置，烧录/FOTA 通用 |
| **FOTA APP 源（新版）** | 编译产物 `*N25-EU-NIC_8909b_*_flash.lod`（hex 产物可能带日期前缀如 `1124-N25-EU-NIC_...`，按类型识别） | 改名为 `N25-R04-STDOPEN_NIC_APP-{新}.lod`（只为配对命名） |
| **烧录整机（非 FOTA）** | `full_8909b_..._flash.lod` / `version\` 下改名版 | ⚠️ **full 禁止做 FOTA 源**（make_fota.py 会拦截 full_/merge_/blfota_/fsroot_/bcpu_） |

**关键认知**：base 与 APP 的版本序列互相独立（如 base 016 对应 APP 10！），配对时不要混淆。

## 工作流

工作区：`fota_work\`（相对当前会话工作目录建，旧固件与改名后的新固件都放这里）。

### Step 1 确认版本对
问清（或从上下文取）：旧版本 base/APP 各自的版本标签、新版本 base/APP 的版本标签。
例："16 做到 20" = base 016→020 + APP 10→20（APP 标签以固件实际命名为准）。
新版本标签可从代码核对：底版本 `nwy_at_cmd_id.c` 的 PRODUCT_VERSION、APP `extapp.c` 的 N25_EU_NIC_APP_VERSION。

**版本标签取法规则（发布版 vs 临时版）**：
- 发布版（PRODUCT_VERSION 无时间戳，如 `N25-R04-STDOPEN_NIC-20`）→ 标签 `020`
- 临时版（带 T 时间戳，如 `N25-R04-STDOPEN_NIC-20-T2611241035`）→ 标签取日期段 `1124`（MMDD；同日多版本加 HHMM，如历史 `09201347`）。历史佐证：`016-0920.pack`、`0920-8909b_...lod`、`19T-...`
- APP 同理（`APP-10` 发布 / `APP-1124` 临时）。**不要把临时版冒充发布号**（20-T2611241035 的标签是 1124，不是 020）

### Step 2 取旧固件（版本服务器 → 远程）
1. `list_files` 旧版本目录（递归）确认文件在。**路径一律用正斜杠**：`//192.168.67.10/版本流转/1.提测版本/1.模块/01 功能模块BU/N25/open/N25-EU-NIC/N25-R04-STDOPEN_NIC-{旧}`（经 JSON 传反斜杠会丢层，正斜杠无坑）
2. `fetch_files`（names 精确指定）：旧 base 裸底版本 + 旧 APP（app\ 下改名版）
3. 远程拉回：`curl -O "http://<AICom网关地址>/files/<文件名>"`（fetch_files 返回值里有现成命令），落到 `fota_work\`

### Step 3 备新固件（编译产物 + 改名）
从 `D:\N25\RDA_8909B\hex\8909b_dualmode_modem_N25_EU_NIC_opencpu_V3_release\`（或对应仓库 hex 目录）取：
- base 新：`8909b_dualmode_modem_*_flash.lod`（**裸，非 full**）→ 改名 `{新}-8909b_dualmode_modem_*_flash.lod`（如 `020-8909b_...`）
- app 新：`*N25-EU-NIC_8909b_*_flash.lod`（可能带日期前缀，如 `1124-N25-EU-NIC_...`）→ 改名 `N25-R04-STDOPEN_NIC_APP-{新}.lod`
放到 `fota_work\`。**改名的意义**：与旧版对称配对（`016-8909b_...`↔`020-8909b_...`、`APP-10`↔`APP-20`），否则 make_fota.py 的配对校验/自动命名会失真。

### Step 4 制包（make_fota.py）
```bash
python scripts\make_fota.py --old <旧base> --new <新base> --old-ver {旧} --new-ver {新} --out-dir fota_work\forward
python scripts\make_fota.py --old <旧app> --new <新app> --old-ver {旧APP} --new-ver {新APP} --out-dir fota_work\forward
```
（scripts 路径相对本 skill 根目录；先 base 后 APP，每步亮结果）

**产物方向规范**：差分包按方向落子文件夹，便于一眼区分——
- `fota_work\forward\` — 正向差分（**升级包**，旧版本 → 新版本）
- `fota_work\backward\` — 反向差分（**回退包**，新版本 → 旧版本）
- 做反向包时：输入文件方向反过来（--old 用新版本固件、--new 用旧版本固件），--old-ver/--new-ver 同步反转，--out-dir 指到 backward；包名自动为 `..._{新}_{旧}.pack`
- **--old-ver/--new-ver 为必填参数**（版本标签必传；make_fota.py 已无 auto 解析，命名直接由标签拼装）
- 命名自动为：发布对 `N25-R04-STDOPEN_NIC_{旧}-{新}.pack`（`-` 连接）；**日期对（临时版标签如 1126）用 `_` 连接**：`N25-R04-STDOPEN_NIC_016_1126.pack`、`N25-R04-STDOPEN_NIC_APP_10_1126.pack`
- 配对校验失败先核对 base/app 是否混搭，确认无误才 `--force`

### Step 5 验证与报告
- 产物在 `fota_work\forward\`（或 backward\），核对包名/大小/SHA256（make_fota.py 输出里都有）
- 向用户报告：包名、大小、SHA256、源文件对照
- （按需）送本地机：`curl -F "file=@<pack>" "http://<AICom网关地址>/upload"`

## 环境适配（换机器必看）

本 skill 可整体拷贝给其他同事使用，但以下两项随机器而变，**不要写死**：
- **AICom 网关地址**（文中 `<AICom网关地址>`）：**执行时动态获取，无需手填**——调 `get_bridge_info` 返回「网关基址」即得（每台机器自动报自己的地址）；`fetch_files` 返回值里的 curl 也已含正确地址，照抄即可。
- **编译仓库路径**（Step 3 的 hex 目录）：各人仓库位置不同，按「对应仓库 hex 目录」自行代入。

跨机器通用项：版本服务器 `\\192.168.67.10\...`（公司内网）、`scripts\` 工具链（随包自带）、Python 3 + Windows。

## 版本服务器速查

`\\192.168.67.10\版本流转\1.提测版本\1.模块\01 功能模块BU\N25\open\N25-EU-NIC\N25-R04-STDOPEN_NIC-{版本}`
目录结构各版本不统一（fota/ 可能在根或 others 下、产物可能嵌套），**一律递归搜，禁止写死相对路径**。

## 注意事项

- 路径经 JSON/工具管道传参时反斜杠会被吞层：**远程发共享路径用 `//server/share/...` 正斜杠**；本机脚本内正常用反斜杠
- 历史 .pack 有长短两套命名（`015-016.pack` 与 `N25-R04-STDOPEN_NIC_016-020.pack`），新包统一用长命名
- full_/merge_/blfota_/fsroot_/bcpu_ 开头的 lod 是整包/分区镜像，不是差分源
