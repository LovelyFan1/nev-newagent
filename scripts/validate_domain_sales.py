import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.services.new_data_loader import NewDataLoader

SEED = 20260421
DATA_ROOT_SHORT = str((BASE_DIR.parent / "7D45~1").resolve())
OUTPUT_DIR = BASE_DIR / "指标计算引擎" / "output_indicators"
REPORT_PATH = BASE_DIR / "scripts" / "test_results" / "validate_domain_sales_report.md"


def pnum(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("%", "").strip()
    if not s or s == "N/A":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def norm_ent(name: str) -> str:
    x = (name or "").strip()
    for suf in ["股份有限公司", "集团有限公司", "有限公司", "集团公司", "公司", "股份", "集团"]:
        x = x.replace(suf, "")
    return x


def cmp(jv: Any, rv: Optional[float], pct=False):
    if rv is None:
        return "⚪", "原始数据缺失"
    n = pnum(jv)
    if n is None:
        return "❌", "JSON缺失"
    if pct and isinstance(jv, str) and "%" in str(jv):
        n = n / 100.0
    if rv == 0:
        return ("✅", "均为0") if abs(n) < 1e-9 else ("❌", "原始0 JSON非0")
    e = abs(n - rv) / abs(rv)
    return ("✅", f"偏差{e*100:.4f}%") if e < 0.001 else ("❌", f"偏差{e*100:.4f}%")


def main():
    random.seed(SEED)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    loader = NewDataLoader(data_root=DATA_ROOT_SHORT)
    sales = loader.load_sales_metric_long()
    raw2 = loader.read_file("2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx")
    hdr = raw2.iloc[0].astype(str).to_dict() if not raw2.empty else {}
    rename_map = {c: f"{c}|{str(hdr.get(c, '')).strip()}" if str(hdr.get(c, '')).strip() not in {"", "nan"} else str(c) for c in raw2.columns}
    raw2 = raw2.iloc[1:].copy().rename(columns=rename_map)
    ent_col = next((c for c in raw2.columns if "厂商名称" in str(c) or "厂商" in str(c)), None)
    date_col = next((c for c in raw2.columns if "数据日期" in str(c) or "日期" in str(c)), None)
    class_col = next((c for c in raw2.columns if "车型大类" in str(c)), None)
    detail_col = next((c for c in raw2.columns if "车型细分" in str(c)), None)
    nev_col = next((c for c in raw2.columns if "销量" in str(c) and "当期值(辆)" in str(c)), None)
    sales_enterprises = set(sales["enterprise_name"].astype(str).str.strip().tolist())

    files = sorted(OUTPUT_DIR.glob("*.json"))
    uniq: Dict[str, Path] = {}
    for p in files:
        d = json.loads(p.read_text(encoding="utf-8"))
        en = str(d.get("enterprise_name", "")).strip()
        if en and (en in sales_enterprises) and en not in uniq:
            uniq[en] = p
    sample = random.sample(list(uniq.values()), k=min(10, len(uniq)))

    cfg = [
        ("汽车总销量", "industry_position.sales_volume", "sales_volume", False),
        ("新能源汽车销量", "industry_position.nev_sales_volume", "nev_sales_volume", False),
        ("新能源市占率/渗透率", "industry_position.nev_penetration", "nev_penetration", True),
    ]
    rows: List[str] = []
    ok = fail = miss = total = 0
    idx = 1
    for p in sample:
        d = json.loads(p.read_text(encoding="utf-8"))
        ent = str(d.get("enterprise_name", ""))
        year = int(str(d.get("report_date", "2022"))[:4])
        picked = random.sample(cfg, k=2)
        subset = sales[sales["year"].fillna(year).astype(int) == year]
        subset = subset[subset["enterprise_name"].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
        sv = subset[subset["metric_name"] == "sales_volume"]["value"]
        nv = subset[subset["metric_name"] == "nev_sales_volume"]["value"]
        rv_nev = None
        if ent_col and date_col and nev_col:
            s2 = raw2[raw2[ent_col].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)].copy()
            if class_col:
                s2 = s2[s2[class_col].astype(str).str.strip().eq("总计")]
            if detail_col:
                s2 = s2[s2[detail_col].astype(str).str.strip().eq("总计")]
            yy = __import__("pandas").to_datetime(s2[date_col], errors="coerce").dt.year
            s2 = s2[yy == year]
            if not s2.empty:
                vals = __import__("pandas").to_numeric(s2[nev_col], errors="coerce").dropna()
                rv_nev = float(vals.sum()) if not vals.empty else 0.0
        for cn, jp, rk, is_pct in picked:
            total += 1
            jv = None
            if rk == "nev_penetration":
                jv = d.get("indicators", {}).get("industry_position", {}).get("nev_penetration")
                rv = None
                if (not sv.empty) and (not nv.empty) and float(sv.iloc[0]) != 0:
                    rv = float(nv.iloc[0]) / float(sv.iloc[0])
            elif rk == "sales_volume":
                jv = d.get("indicators", {}).get("industry_position", {}).get("sales_volume")
                if jv is None:
                    jv = d.get("indicators", {}).get("industry_position", {}).get("sales_volume_total")
                rv = rv_nev if rv_nev is not None else (None if sv.empty else float(sv.iloc[0]))
            else:
                jv = d.get("indicators", {}).get("industry_position", {}).get("nev_sales_volume")
                rv = rv_nev if rv_nev is not None else (None if nv.empty else float(nv.iloc[0]))

            m, note = cmp(jv, rv, pct=is_pct)
            if m == "✅":
                ok += 1
            elif m == "❌":
                fail += 1
            else:
                miss += 1
            rows.append(
                f"| {idx} | {ent} | {cn} | {year} | {jv} | {rv if rv is not None else 'N/A'} | "
                f"{'1/2产销文件' if rv is not None else '原始缺失'} | {m} | {note} |"
            )
            idx += 1

    comparable = ok + fail
    rate = (ok / comparable * 100.0) if comparable else 0.0
    md = [
        "# 销量域随机抽样验证报告",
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
