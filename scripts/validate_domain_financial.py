import json
import math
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
REPORT_PATH = BASE_DIR / "scripts" / "test_results" / "validate_domain_financial_report.md"


def pnum(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("%", "").replace(",", "").strip()
    if not s or s == "N/A":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def jget(d: Dict[str, Any], path: str) -> Any:
    cur = d
    for p in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(p)
    return cur


def cmp(json_val: Any, raw_val: Optional[float], percent: bool = False) -> tuple[str, str]:
    if raw_val is None or (isinstance(raw_val, float) and math.isnan(raw_val)):
        return "⚪", "原始数据缺失"
    jv = pnum(json_val)
    if jv is None:
        return "❌", "JSON值缺失/不可解析"
    if percent and isinstance(json_val, str) and "%" in str(json_val):
        jv = jv / 100.0
    if raw_val == 0:
        return ("✅", "均为0") if abs(jv) < 1e-9 else ("❌", "原始为0但JSON非0")
    err = abs(jv - raw_val) / abs(raw_val)
    return ("✅", f"偏差{err*100:.4f}%") if err < 0.001 else ("❌", f"偏差{err*100:.4f}%")


def norm_ent(name: str) -> str:
    x = (name or "").strip()
    for suf in ["股份有限公司", "集团有限公司", "有限公司", "集团公司", "公司", "股份", "集团"]:
        x = x.replace(suf, "")
    return x


def row_by_ent(df: pd.DataFrame, col: str, ent: str) -> pd.DataFrame:
    e = norm_ent(ent)
    m = df[col].astype(str).str.contains(re.escape(e), na=False)
    return df[m]


def main() -> None:
    random.seed(SEED)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    loader = NewDataLoader(data_root=DATA_ROOT_SHORT)
    fin = loader.load_financial_metric_long()

    metric_cfg = [
        ("营业收入", "financial_health.revenue", "revenue", False),
        ("净利润", "financial_health.net_profit", "net_profit", False),
        ("总资产", "financial_health.total_assets", "total_assets", False),
        ("ROE", "financial_health.roe", "roe", True),
        ("流动比率", "financial_health.current_ratio", "current_ratio", False),
        ("速动比率", "financial_health.quick_ratio", "quick_ratio", False),
        ("资产负债率", "financial_health.debt_asset_ratio", "debt_asset_ratio", False),
    ]

    # 直接读取比率源，避免脚本误判
    ratio26 = loader.read_file("26汽车A股上市公司偿债能力指标（269家，12个指标，2006-2022）.xlsx")
    ratio28 = loader.read_file("28汽车A股上市公司盈利能力指标（269家，6个指标，2006-2022）.xlsx")

    files = sorted(OUTPUT_DIR.glob("*.json"))
    uniq: Dict[str, Path] = {}
    for p in files:
        d = json.loads(p.read_text(encoding="utf-8"))
        en = str(d.get("enterprise_name", "")).strip()
        if en and en not in uniq:
            uniq[en] = p
    sample = random.sample(list(uniq.values()), k=min(10, len(uniq)))

    rows: List[str] = []
    ok = fail = miss = total = 0
    idx = 1
    for p in sample:
        d = json.loads(p.read_text(encoding="utf-8"))
        ent = str(d.get("enterprise_name", ""))
        year = int(str(d.get("report_date", "2022"))[:4])
        picked = random.sample(metric_cfg, k=2)
        for cn, jp, rk, is_pct in picked:
            total += 1
            jv = jget(d.get("indicators", {}), jp)
            sub = fin[fin["metric_name"] == rk]
            sub = sub[sub["year"].fillna(year).astype(int) == year]
            sub = sub[sub["enterprise_name"].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
            rv = None if sub.empty else float(sub.iloc[0]["value"])
            if rk == "quick_ratio":
                ent_col = next((c for c in ratio26.columns if "公司" in str(c) or "企业" in str(c) or "证券简称" in str(c)), None)
                if ent_col is not None:
                    cand_cols = [c for c in ratio26.columns if "速动比率" in str(c) and str(year) in str(c)]
                    if cand_cols:
                        s2 = ratio26[ratio26[ent_col].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
                        if not s2.empty:
                            rv2 = pnum(s2.iloc[0][cand_cols[0]])
                            if rv2 is not None:
                                rv = rv2
            if rk == "roe":
                ent_col2 = next((c for c in ratio28.columns if "公司" in str(c) or "企业" in str(c) or "证券简称" in str(c)), None)
                if ent_col2 is not None:
                    cand_cols2 = [c for c in ratio28.columns if "净资产收益率" in str(c) and str(year) in str(c)]
                    if cand_cols2:
                        s3 = ratio28[ratio28[ent_col2].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
                        if not s3.empty:
                            rv3 = pnum(s3.iloc[0][cand_cols2[0]])
                            if rv3 is not None:
                                if "%" in str(cand_cols2[0]):
                                    rv3 = rv3 / 100.0
                                rv = rv3
            m, note = cmp(jv, rv, percent=is_pct)
            if m == "✅":
                ok += 1
            elif m == "❌":
                fail += 1
            else:
                miss += 1
            rows.append(
                f"| {idx} | {ent} | {cn} | {year} | {jv} | {rv if rv is not None else 'N/A'} | "
                f"{'24/26/28财务指标文件' if rv is not None else '原始缺失'} | {m} | {note} |"
            )
            idx += 1

    comparable = ok + fail
    rate = (ok / comparable * 100.0) if comparable else 0.0
    md = [
        "# 财务域随机抽样验证报告",
        "",
        f"- 抽样企业数：{len(sample)}",
        f"- 抽样指标数：{total}",
        f"- 可比对数：{comparable}",
        f"- 成功数：{ok}",
        f"- 失败数：{fail}",
        f"- 原始缺失：{miss}",
        f"- 成功率：{rate:.2f}%",
        "",
        "| 序号 | 企业名 | 指标名 | 年份 | JSON中的值 | 原始Excel中的值 | 原始数据来源 | 是否匹配 | 偏差说明 |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        *rows,
    ]
    REPORT_PATH.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
