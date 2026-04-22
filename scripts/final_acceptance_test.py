import json
import math
import random
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.services.new_data_loader import NewDataLoader

SEED = 20260421
DATA_ROOT_SHORT = str((BASE_DIR.parent / "7D45~1").resolve())
OUTPUT_DIR = BASE_DIR / "指标计算引擎" / "output_indicators"
REPORT_PATH = BASE_DIR / "scripts" / "test_results" / "final_acceptance_report.md"


def pnum(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        if isinstance(v, float) and math.isnan(v):
            return None
        return float(v)
    s = str(v).replace("%", "").replace(",", "").strip()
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


def cmp_value(json_val: Any, raw_val: Optional[float], percent: bool = False) -> Tuple[str, str, Optional[float]]:
    if raw_val is None:
        return "⚪", "原始数据缺失", None
    jv = pnum(json_val)
    if jv is None:
        return "❌", "JSON值缺失/不可解析", None
    if percent and isinstance(json_val, str) and "%" in str(json_val):
        jv = jv / 100.0
    if raw_val == 0:
        if abs(jv) < 1e-9:
            return "✅", "均为0", 0.0
        return "❌", "原始为0但JSON非0", None
    err = abs(jv - raw_val) / abs(raw_val)
    if err < 0.001:
        return "✅", f"偏差{err*100:.4f}%", err
    return "❌", f"偏差{err*100:.4f}%", err


@dataclass
class SampleResult:
    domain: str
    enterprise: str
    metric: str
    year: int
    json_val: Any
    raw_val: Any
    deviation: str
    status: str
    reason: str


def load_json_index() -> Dict[str, Path]:
    files = sorted(OUTPUT_DIR.glob("*.json"))
    if not files:
        raise RuntimeError("output_indicators 目录无JSON文件")
    uniq: Dict[str, Path] = {}
    for p in files:
        d = json.loads(p.read_text(encoding="utf-8"))
        en = str(d.get("enterprise_name", "")).strip()
        if en and en not in uniq:
            uniq[en] = p
    if not uniq:
        raise RuntimeError("JSON文件解析后未找到企业名")
    return uniq


def main() -> int:
    random.seed(SEED)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    loader = NewDataLoader(data_root=DATA_ROOT_SHORT)
    json_index = load_json_index()
    enterprises = list(json_index.keys())

    fin = loader.load_financial_metric_long()
    sales = loader.load_sales_metric_long()
    legal = loader.read_file("31汽车上市公司诉讼仲裁数据(200308-202303).xlsx")
    ratio26 = loader.read_file("26汽车A股上市公司偿债能力指标（269家，12个指标，2006-2022）.xlsx")
    ratio28 = loader.read_file("28汽车A股上市公司盈利能力指标（269家，6个指标，2006-2022）.xlsx")

    # 销量原始口径（与validate_domain_sales一致）
    raw2 = loader.read_file("2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx")
    hdr = raw2.iloc[0].astype(str).to_dict() if not raw2.empty else {}
    rename_map = {c: f"{c}|{str(hdr.get(c, '')).strip()}" if str(hdr.get(c, '')).strip() not in {"", "nan"} else str(c) for c in raw2.columns}
    raw2 = raw2.iloc[1:].copy().rename(columns=rename_map)
    ent_col2 = next((c for c in raw2.columns if "厂商名称" in str(c) or "厂商" in str(c)), None)
    date_col2 = next((c for c in raw2.columns if "数据日期" in str(c) or "日期" in str(c)), None)
    class_col2 = next((c for c in raw2.columns if "车型大类" in str(c)), None)
    detail_col2 = next((c for c in raw2.columns if "车型细分" in str(c)), None)
    sales_col2 = next((c for c in raw2.columns if "销量" in str(c) and "当期值(辆)" in str(c)), None)
    prod_col2 = next((c for c in raw2.columns if "产量" in str(c) and "当期值(辆)" in str(c)), None)

    # 司法原始列
    ent_col_l = next((c for c in legal.columns if "公司简称" in str(c) or "公司名称" in str(c)), None)
    date_col_l = next((c for c in legal.columns if "公告日期" in str(c)), None)
    amt_col_l = next((c for c in legal.columns if "涉案金额（元）" in str(c) or "涉案金额" in str(c)), None)

    domain_metrics = {
        "财务": [
            ("revenue", "financial_health.revenue", False),
            ("net_profit", "financial_health.net_profit", False),
            ("total_assets", "financial_health.total_assets", False),
            ("current_ratio", "financial_health.current_ratio", False),
            ("quick_ratio", "financial_health.quick_ratio", False),
            ("roe", "financial_health.roe", True),
        ],
        "销量": [
            ("sales_volume", "industry_position.sales_volume", False),
            ("nev_sales_volume", "industry_position.nev_sales_volume", False),
            ("production_volume", "industry_position.production_volume", False),
        ],
        "司法": [
            ("lawsuit_count", "legal_risk.lawsuit_count", False),
            ("lawsuit_total_amount", "legal_risk.lawsuit_total_amount", False),
        ],
    }

    results: List[SampleResult] = []
    summary: Dict[str, Dict[str, float]] = {}
    failure_items: List[SampleResult] = []

    for domain, metrics in domain_metrics.items():
        sample_ents = random.sample(enterprises, k=min(30, len(enterprises)))
        ok = fail = miss = total = 0
        for ent in sample_ents:
            d = json.loads(json_index[ent].read_text(encoding="utf-8"))
            year = int(str(d.get("report_date", "2022"))[:4])
            picked = random.sample(metrics, k=2)
            for metric_name, json_path, is_pct in picked:
                total += 1
                jv = d.get("indicators", {})
                for k in json_path.split("."):
                    jv = jv.get(k) if isinstance(jv, dict) else None

                rv: Optional[float] = None
                if domain == "财务":
                    sub = fin[(fin["metric_name"] == metric_name) & (fin["year"].fillna(year).astype(int) == year)]
                    sub = sub[sub["enterprise_name"].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
                    rv = None if sub.empty else float(sub.iloc[0]["value"])
                    if metric_name == "quick_ratio":
                        ec = next((c for c in ratio26.columns if "公司" in str(c) or "企业" in str(c) or "证券简称" in str(c)), None)
                        cc = [c for c in ratio26.columns if "速动比率" in str(c) and str(year) in str(c)]
                        if ec and cc:
                            s2 = ratio26[ratio26[ec].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
                            if not s2.empty:
                                x = pnum(s2.iloc[0][cc[0]])
                                if x is not None:
                                    rv = x
                    if metric_name == "roe":
                        ec = next((c for c in ratio28.columns if "公司" in str(c) or "企业" in str(c) or "证券简称" in str(c)), None)
                        cc = [c for c in ratio28.columns if "净资产收益率" in str(c) and str(year) in str(c)]
                        if ec and cc:
                            s3 = ratio28[ratio28[ec].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
                            if not s3.empty:
                                x = pnum(s3.iloc[0][cc[0]])
                                if x is not None:
                                    rv = x / 100.0 if "%" in str(cc[0]) or abs(x) > 1 else x
                elif domain == "销量":
                    subset = sales[(sales["year"].fillna(year).astype(int) == year)]
                    subset = subset[subset["enterprise_name"].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)]
                    if metric_name in {"sales_volume", "nev_sales_volume", "production_volume"}:
                        v = subset[subset["metric_name"] == metric_name]["value"]
                        rv = None if v.empty else float(v.iloc[0])
                    # 用原始文件复核
                    if ent_col2 and date_col2:
                        s2 = raw2[raw2[ent_col2].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)].copy()
                        if class_col2:
                            s2 = s2[s2[class_col2].astype(str).str.strip().eq("总计")]
                        if detail_col2:
                            s2 = s2[s2[detail_col2].astype(str).str.strip().eq("总计")]
                        yy = pd.to_datetime(s2[date_col2], errors="coerce").dt.year
                        s2 = s2[yy == year]
                        col = sales_col2 if metric_name in {"sales_volume", "nev_sales_volume"} else prod_col2
                        if col and not s2.empty:
                            vals = pd.to_numeric(s2[col], errors="coerce").dropna()
                            if not vals.empty:
                                rv = float(vals.sum())
                else:  # 司法
                    if ent_col_l and date_col_l:
                        s = legal[legal[ent_col_l].astype(str).str.contains(re.escape(norm_ent(ent)), na=False)].copy()
                        yy = pd.to_datetime(s[date_col_l], errors="coerce").dt.year
                        s = s[yy == year]
                        if metric_name == "lawsuit_count":
                            rv = float(len(s)) if not s.empty else 0.0
                        elif metric_name == "lawsuit_total_amount" and amt_col_l and not s.empty:
                            vals = pd.to_numeric(s[amt_col_l], errors="coerce").dropna()
                            rv = float(vals.sum()) if not vals.empty else 0.0

                status, reason, err = cmp_value(jv, rv, percent=is_pct)
                dev = f"{err*100:.4f}%" if err is not None else "N/A"
                item = SampleResult(domain, ent, metric_name, year, jv, rv if rv is not None else "N/A", dev, status, reason)
                results.append(item)
                if status == "✅":
                    ok += 1
                elif status == "❌":
                    fail += 1
                    failure_items.append(item)
                else:
                    miss += 1

        comparable = ok + fail
        rate = (ok / comparable * 100.0) if comparable else 0.0
        summary[domain] = {
            "sample_enterprises": len(sample_ents),
            "sample_points": total,
            "ok": ok,
            "fail": fail,
            "miss": miss,
            "rate": rate,
        }

    all_ok = sum(int(v["ok"]) for v in summary.values())
    all_fail = sum(int(v["fail"]) for v in summary.values())
    all_cmp = all_ok + all_fail
    overall_rate = (all_ok / all_cmp * 100.0) if all_cmp else 0.0

    lines: List[str] = []
    lines.append("# 阶段二最终验收报告")
    lines.append("")
    lines.append("## 3.1 验收概况")
    lines.append(f"- 验收时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    for d in ["财务", "销量", "司法"]:
        s = summary[d]
        lines.append(
            f"- {d}域：抽样企业{s['sample_enterprises']:.0f}，抽样指标点{s['sample_points']:.0f}，成功{s['ok']:.0f}，失败{s['fail']:.0f}，成功率{s['rate']:.2f}%"
        )
    lines.append(f"- 综合成功率：{overall_rate:.2f}%")
    lines.append("")
    lines.append("## 3.2 详细结果表格（分域展示）")
    lines.append("")
    lines.append("| 域 | 企业名 | 指标名 | 年份 | JSON值 | 原始值 | 偏差 | 状态 |")
    lines.append("|----|--------|--------|------|--------|--------|------|------|")
    for r in results:
        lines.append(f"| {r.domain} | {r.enterprise} | {r.metric} | {r.year} | {r.json_val} | {r.raw_val} | {r.deviation} | {r.status} |")

    lines.append("")
    lines.append("## 3.3 失败案例分析")
    if not failure_items:
        lines.append("- 未发现失败案例。")
    else:
        for f in failure_items:
            lines.append(f"- {f.domain} / {f.enterprise} / {f.metric}: {f.reason}（JSON={f.json_val}, RAW={f.raw_val}）")

    lines.append("")
    lines.append("## 3.4 最终结论")
    reached = overall_rate >= 98.0 and not failure_items
    lines.append(f"- 综合成功率是否达标：{'是' if overall_rate >= 98.0 else '否'}（{overall_rate:.2f}%）")
    lines.append(f"- 是否发现新的系统性问题：{'否' if not failure_items else '是'}")
    lines.append(f"- 是否可安全进入阶段三：{'是' if reached else '否'}")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

    if failure_items:
        return 2
    return 0


if __name__ == "__main__":
    code = main()
    raise SystemExit(code)

