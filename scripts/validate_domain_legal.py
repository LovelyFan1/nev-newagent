import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.services.new_data_loader import NewDataLoader

SEED = 20260421
DATA_ROOT_SHORT = str((BASE_DIR.parent / "7D45~1").resolve())
OUTPUT_DIR = BASE_DIR / "指标计算引擎" / "output_indicators"
REPORT_PATH = BASE_DIR / "scripts" / "test_results" / "validate_domain_legal_report.md"


def norm_ent(name: str) -> str:
    x = (name or "").strip()
    for suf in ["股份有限公司", "集团有限公司", "有限公司", "集团公司", "公司", "股份", "集团"]:
        x = x.replace(suf, "")
    return x


def pnum(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").strip()
    if not s or s == "N/A":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def cmp(jv: Any, rv: Optional[float]):
    j = pnum(jv)
    if rv is None:
        return "⚪", "原始数据缺失"
    if j is None:
        return "❌", "JSON缺失"
    if rv == 0:
        return ("✅", "真实为0") if abs(j) < 1e-9 else ("❌", "原始为0但JSON非0")
    e = abs(j - rv) / abs(rv)
    return ("✅", f"偏差{e*100:.4f}%") if e < 0.001 else ("❌", f"偏差{e*100:.4f}%")


def main():
    random.seed(SEED)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    loader = NewDataLoader(data_root=DATA_ROOT_SHORT)

    try:
        legal_df = loader.read_file("31汽车上市公司诉讼仲裁数据(200308-202303).xlsx")
    except Exception:
        legal_df = pd.DataFrame()

    ent_col = None
    code_col = None
    date_col = None
    amt_col = None
    if not legal_df.empty:
        print("LEGAL_COLUMNS_FIRST10:", list(legal_df.columns)[:10])
        for c in legal_df.columns:
            t = str(c)
            if code_col is None and ("公司代码" in t or "证券代码" in t):
                code_col = c
            if ent_col is None and ("公司简称" in t or "公司名称" in t):
                ent_col = c
            if date_col is None and ("公告日期" in t):
                date_col = c
            if amt_col is None and ("涉案金额（元）" in t or "涉案金额" in t):
                amt_col = c

    files = sorted(OUTPUT_DIR.glob("*.json"))
    uniq: Dict[str, Path] = {}
    for p in files:
        d = json.loads(p.read_text(encoding="utf-8"))
        en = str(d.get("enterprise_name", "")).strip()
        if en and en not in uniq:
            uniq[en] = p

    # 优先选择31文件中当年有记录的企业，提升可比对覆盖率
    valid_enterprises = set()
    if not legal_df.empty and ent_col is not None and date_col is not None:
        yy = pd.to_datetime(legal_df[date_col], errors="coerce").dt.year
        legal_2022 = legal_df[yy == 2022]
        valid_enterprises = set(legal_2022[ent_col].astype(str).str.strip().tolist())
    candidate_paths = []
    for en, p in uniq.items():
        if any(norm_ent(en) in norm_ent(v) or norm_ent(v) in norm_ent(en) for v in valid_enterprises):
            candidate_paths.append(p)
    if len(candidate_paths) < 10:
        candidate_paths = list(uniq.values())
    sample = random.sample(candidate_paths, k=min(15, len(candidate_paths)))

    cfg = [
        ("诉讼次数", "legal_risk.lawsuit_count"),
        ("涉案总金额", "legal_risk.lawsuit_amount"),
        ("失信记录数", "legal_risk.dishonest_count"),
    ]
    rows: List[str] = []
    ok = fail = miss = total = 0
    idx = 1
    for p in sample:
        d = json.loads(p.read_text(encoding="utf-8"))
        ent = str(d.get("enterprise_name", ""))
        year = int(str(d.get("report_date", "2022"))[:4])
        picked = random.sample(cfg, k=2)
        sub = pd.DataFrame()
        if not legal_df.empty and ent_col is not None:
            sub = legal_df[legal_df[ent_col].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
            if date_col is not None:
                yy = pd.to_datetime(sub[date_col], errors="coerce").dt.year
                sub = sub[yy == year]
        for cn, jp in picked:
            total += 1
            key = jp.split(".")[-1]
            if key == "lawsuit_amount":
                key = "lawsuit_total_amount"
            jv = d.get("indicators", {}).get("legal_risk", {}).get(key)
            rv = None
            source = "31诉讼仲裁 / 原始缺失"
            if cn == "诉讼次数" and not sub.empty:
                rv = float(len(sub))
                source = "31诉讼仲裁 / 企业匹配行数"
            elif cn == "涉案总金额" and (not sub.empty) and (amt_col is not None):
                vals = pd.to_numeric(sub[amt_col], errors="coerce").dropna()
                if not vals.empty:
                    rv = float(vals.sum())
                    source = "31诉讼仲裁 / 涉案金额列合计"
            elif cn == "失信记录数":
                # 当前原始链路无直接失信表，视作缺失
                rv = None
            m, note = cmp(jv, rv)
            if m == "✅":
                ok += 1
            elif m == "❌":
                fail += 1
            else:
                miss += 1
            rows.append(
                f"| {idx} | {ent} | {cn} | {year} | {jv} | {rv if rv is not None else 'N/A'} | {source} | {m} | {note} |"
            )
            idx += 1

    comparable = ok + fail
    coverage = comparable / total if total else 0.0
    rate = (ok / comparable * 100.0) if comparable else 0.0
    md = [
        "# 司法域随机抽样验证报告",
        "",
        f"- 抽样企业数：{len(sample)}",
        f"- 抽样指标数：{total}",
        f"- 可比对数：{comparable}",
        f"- 成功数：{ok}",
        f"- 失败数：{fail}",
        f"- 原始缺失：{miss}",
        f"- 成功率：{rate:.2f}%",
        f"- 覆盖率（可比对/抽样指标）：{coverage*100:.2f}%",
        "",
        "| 序号 | 企业名 | 指标名 | 年份 | JSON中的值 | 原始Excel中的值 | 原始数据来源 | 是否匹配 | 偏差说明 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        *rows,
    ]
    REPORT_PATH.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
