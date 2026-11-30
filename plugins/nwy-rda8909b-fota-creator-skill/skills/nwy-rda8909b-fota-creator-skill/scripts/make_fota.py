# -*- coding: utf-8 -*-
"""
make_fota.py — RDA8909B FOTA 差分包制作引擎
===========================================
驱动 fota_creator2.exe 生成差分升级包 .pack。
配对校验固化在此（移植自 fota_gui.py 的 split_versions / pair_warning）；版本标签必填，命名直接由标签拼装。
工具链位置: <skill>/scripts/fota_creator_v1.0-11/fota/（可用环境变量 FOTA_TOOL_DIR 覆盖）。

选源规则（硬护栏）：
  - 底版本(base)：只能用【裸底版本】 8909b_dualmode_modem_*_flash.lod（或带版本前缀的
    016-8909b_dualmode_modem_*_flash.lod）。禁止 full_/merge_/blfota_/fsroot_/bcpu_ 开头
    的文件做 FOTA 源——full 整包只供烧录工具整机烧录。
  - APP：N25-EU-NIC_*_flash.lod 或 N25-R04-STDOPEN_NIC_APP-XX.lod 均可（同一内容，
    后者是为 FOTA 配对改的名），烧录/FOTA 通用。

用法：
  python make_fota.py --old <旧lod> --new <新lod> [选项]
  选项：
    --out-name    输出包名（默认自动命名 {前缀}_{旧}-{新}.pack）
    --old-ver     旧版本标签，如 016 / 1126（必填）
    --new-ver     新版本标签，如 020 / 1126（必填）
    --mode        base / app / auto（默认 auto 按文件名判断，影响包名前缀）
    --offset      默认 0x10000      --chunk 默认 32
    --creator     默认 fota_creator2.exe（可选 fota_creator1.exe）
    --force       忽略配对校验警告强制打包
    --out-dir     输出目录（默认当前目录）
  退出码：0=成功 1=失败
"""
import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
_env_tool = os.environ.get("FOTA_TOOL_DIR", "").strip()
TOOL_DIR = Path(_env_tool) if _env_tool else SCRIPT_DIR / "fota_creator_v1.0-11" / "fota"

DEFAULT_CREATOR = "fota_creator2.exe"
DEFAULT_OFFSET = "0x10000"
DEFAULT_CHUNK = "32"
PREFIX_BASE = "N25-R04-STDOPEN_NIC"
PREFIX_APP = "N25-R04-STDOPEN_NIC_APP"

# 禁止做 FOTA 源的文件前缀（整包/分区镜像，只供烧录或其他用途）
FORBIDDEN_PREFIXES = ("full_", "merge_", "blfota_", "fsroot_", "bcpu_")


# ============================================================
# 命名/校验规则（移植自 fota_gui.py，勿随意改动语义）
# ============================================================
def split_versions(old_path: str, new_path: str):
    """从两个文件名中解析出版本号片段。返回 (旧版, 新版, 公共前缀stem)。"""
    o = os.path.splitext(os.path.basename(old_path))[0]
    n = os.path.splitext(os.path.basename(new_path))[0]

    i = 0
    while i < min(len(o), len(n)) and o[i] == n[i]:
        i += 1
    pre = o[:i]

    j = 0
    limit = min(len(o), len(n)) - i
    while j < limit and o[len(o) - 1 - j] == n[len(n) - 1 - j]:
        j += 1

    # 共享的数字尾缀归还版本号: APP-10/APP-20 公共尾 '0' 属于版本号而非公共后缀,
    # 否则版本被解析成 1/2, 配对校验与自动命名双双失真
    d = 0
    while d < j and o[len(o) - 1 - d].isdigit():
        d += 1
    om = o[i:len(o) - j + d] if (j - d) else o[i:]
    nm = n[i:len(n) - j + d] if (j - d) else n[i:]

    if om and nm:
        # 把公共前缀末尾的数字/字母还给版本号（APP-10 / APP-19 -> 10 / 19）
        while pre and pre[-1].isalnum():
            om = pre[-1] + om
            nm = pre[-1] + nm
            pre = pre[:-1]
        stem = pre.rstrip("-_ ")
        return om, nm, stem

    if not om and not nm:
        do = os.path.basename(os.path.dirname(old_path))
        dn = os.path.basename(os.path.dirname(new_path))
        return (do or "old"), (dn or "new"), ""

    return (pre + om), (pre + nm), ""


def ver_sep(*vers):
    """版本对连接符: 任一标签是日期风格(纯数字>=4位, 如 1126/09201347) 用 '_', 否则 '-'。
    日期包一眼可辨: N25-R04-STDOPEN_NIC_016_1126.pack vs 发布包 N25-R04-STDOPEN_NIC_016-020.pack"""
    for v in vers:
        t = str(v).strip()
        if t.isdigit() and len(t) >= 4:
            return "_"
    return "-"


def pair_check(old_path: str, new_path: str):
    """检查新旧文件命名结构是否一致，不一致返回警告文案（打包会报 base address mismatch）。"""
    o = os.path.splitext(os.path.basename(old_path))[0]
    n = os.path.splitext(os.path.basename(new_path))[0]
    try:
        ov, nv, _ = split_versions(old_path, new_path)
    except Exception:
        return None
    if ov and nv:
        bad = False
        a = ov.rstrip("-_ ")
        b = nv.rstrip("-_ ")
        # 情形1: 版本号片段不对称（如 '19T-N25-EU-NIC' vs '19T1'），典型的新旧固件混搭
        if ("-" in a or "_" in a or "-" in b or "_" in b) and a != b:
            bad = True
        # 情形2: 去掉版本号后剩余部分不一致
        elif o.replace(ov, "", 1) != n.replace(nv, "", 1):
            bad = True
        if bad:
            return ("新旧文件命名结构不一致，可能不是同一组固件：\n"
                    "  旧: %s\n  新: %s\n"
                    "这样打包会报 base address mismatch。"
                    "请确认两个文件是同一系列（例如同为底版本，或同为 APP 版本）。") % (o, n)
    return None


def classify_file(name: str) -> str:
    ns = os.path.basename(name).lower()
    if "n25-eu-nic_" in ns or "stdopen_nic_app" in ns:
        return "app"
    if "full_" in ns:
        return "base-full"
    if "dualmode_modem" in ns:
        return "base"
    return "unknown"


def source_check(path: Path, role: str) -> str:
    """选源护栏: 返回错误文本, 空串=通过。"""
    ns = path.name.lower()
    for p in FORBIDDEN_PREFIXES:
        if ns.startswith(p):
            return ("[选源违规] {} 不能做 FOTA 源: {}\n"
                    "  full_/merge_/blfota_/fsroot_/bcpu_ 是整包或分区镜像, 只供烧录/其他用途。\n"
                    "  底版本请用裸底版本 8909b_dualmode_modem_*_flash.lod"
                    "(可带版本前缀, 如 016-8909b_...)").format(role, path.name)
    return ""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


# ============================================================
# 主流程
# ============================================================
def main() -> int:
    ap = argparse.ArgumentParser(description="RDA8909B FOTA 差分包制作")
    ap.add_argument("--old", required=True, help="旧版本 lod 路径")
    ap.add_argument("--new", required=True, help="新版本 lod 路径")
    ap.add_argument("--out-name", default="", help="输出包名(默认自动命名)")
    ap.add_argument("--old-ver", required=True, help="旧版本标签, 如 016 / 1126(必填)")
    ap.add_argument("--new-ver", required=True, help="新版本标签, 如 020 / 1126(必填)")
    ap.add_argument("--mode", default="auto", choices=["auto", "base", "app"])
    ap.add_argument("--offset", default="")
    ap.add_argument("--chunk", default="")
    ap.add_argument("--creator", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--out-dir", default=".")
    a = ap.parse_args()

    old_p = Path(a.old)
    new_p = Path(a.new)
    for role, p in (("旧版本", old_p), ("新版本", new_p)):
        if not p.is_file():
            print("[文件不存在] {}: {}".format(role, p))
            return 1
        err = source_check(p, role)
        if err:
            print(err)
            return 1

    warn = pair_check(str(old_p), str(new_p))
    if warn and not a.force:
        print("[配对校验失败] (确认无误可 --force 强制)")
        print(warn)
        return 1

    mode = a.mode
    if mode == "auto":
        kinds = {classify_file(old_p.name), classify_file(new_p.name)}
        mode = "app" if "app" in kinds else "base"
    if mode not in ("base", "app"):
        print("[参数错误] mode: base/app/auto")
        return 1

    out_name = "{}_{}{}{}.pack".format(
        PREFIX_APP if mode == "app" else PREFIX_BASE,
        a.old_ver.strip(), ver_sep(a.old_ver, a.new_ver), a.new_ver.strip())
    if a.out_name:
        out_name = a.out_name
    out_p = Path(a.out_name) if (a.out_name and Path(a.out_name).is_absolute()) else Path(a.out_dir) / out_name
    out_p.parent.mkdir(parents=True, exist_ok=True)

    offset = a.offset.strip() or DEFAULT_OFFSET
    chunk = a.chunk.strip() or DEFAULT_CHUNK
    exe = TOOL_DIR / (a.creator.strip() or DEFAULT_CREATOR)
    if not exe.exists():
        print("[工具缺失] 找不到 {}".format(exe))
        return 1

    lod_arg = "{},{},{},{}".format(old_p.resolve(), new_p.resolve(), offset, chunk)
    cmd = [str(exe), "--lod", lod_arg, str(out_p.resolve())]
    print("命令: {}".format(" ".join(cmd)))
    try:
        proc = subprocess.run(
            cmd, cwd=str(TOOL_DIR), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", timeout=300,
            creationflags=0x08000000)
        rc = proc.returncode
        tail = "\n".join([x for x in (proc.stdout or "").splitlines() if x.strip()][-8:])
    except subprocess.TimeoutExpired:
        rc, tail = -9, "[超时] creator 运行超过 300s"
    except Exception as e:
        rc, tail = -8, "[异常] {}".format(e)

    ok = (rc == 0 and out_p.is_file() and out_p.stat().st_size > 0)
    print()
    print("=== 打包结果: {} ===".format("成功" if ok else "失败"))
    print("旧版本: {} ({} / {})".format(old_p.name, mode, os.path.splitext(old_p.name)[0]))
    print("新版本: {} ({} / {})".format(new_p.name, mode, os.path.splitext(new_p.name)[0]))
    print("返回码: {}".format(rc))
    if out_p.is_file():
        print("产物:   {} ({:.1f} KB)".format(out_p.resolve(), out_p.stat().st_size / 1024))
        if ok:
            print("SHA256: {}".format(sha256(out_p)))
    if warn:
        print("[配对警告已忽略(--force)]")
        print(warn)
    if tail:
        print("creator 输出(末尾):")
        print(tail)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
