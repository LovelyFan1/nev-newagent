import csv
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.services.new_data_loader import NewDataLoader

OUTPUT_DIR = BASE_DIR / "指标计算引擎" / "output_indicators"
RESULT_CSV = BASE_DIR / "scripts" / "full_scan_results.csv"
DATA_ROOT_SHORT = str((BASE_DIR.parent / "7D45~1").resolve())


def pnum(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        if isinstance(v, float) and pd.isna(v):
            return None
        return float(v)
    s = str(v).replace("%", "").replace(",", "").strip()
    if not s or s.lower() in {"none", "nan", "null", "n/a"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_year(report_date: Any, fallback: int = 2022) -> int:
    if report_date is None:
        return fallback
    m = re.search(r"(19|20)\d{2}", str(report_date))
    return int(m.group(0)) if m else fallback


def add_issue(
    out: List[Dict[str, Any]],
    enterprise: str,
    stock_code: str,
    metric: str,
    year: int,
    value: Any,
    issue_type: str,
    suggestion: str,
) -> None:
    out.append(
        {
            "企业名": enterprise,
            "证券代码": stock_code,
            "异常指标名": metric,
            "年份": year,
            "JSON中的值": value,
            "异常类型": issue_type,
            "建议修复方向": suggestion,
        }
    )


def main() -> int:
    files = sorted(OUTPUT_DIR.glob("*.json"))
    if not files:
        raise RuntimeError("output_indicators 下无JSON文件")

    loader = NewDataLoader(data_root=DATA_ROOT_SHORT)
    legal_df = loader.read_file("31汽车上市公司诉讼仲裁数据(200308-202303).xlsx")
    legal_ent_col = next((c for c in legal_df.columns if "公司简称" in str(c) or "公司名称" in str(c)), None)
    legal_date_col = next((c for c in legal_df.columns if "公告日期" in str(c)), None)

    anomalies: List[Dict[str, Any]] = []
    history: Dict[Tuple[str, str], List[Tuple[int, float]]] = {}

    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        enterprise = str(data.get("enterprise_name", "")).strip()
        stock_code = str(data.get("stock_code", "")).strip()
        year = parse_year(data.get("report_date"))
        indicators = data.get("indicators", {}) if isinstance(data.get("indicators"), dict) else {}

        fin = indicators.get("financial_health", {}) if isinstance(indicators.get("financial_health"), dict) else {}
        ind = indicators.get("industry_position", {}) if isinstance(indicators.get("industry_position"), dict) else {}
        leg = indicators.get("legal_risk", {}) if isinstance(indicators.get("legal_risk"), dict) else {}

        # 1) 财务指标零值/空值异常
        for m in ["revenue", "net_profit", "total_assets", "current_ratio", "quick_ratio", "roe"]:
            v = fin.get(m)
            n = pnum(v)
            if n is None:
                add_issue(
                    anomalies, enterprise, stock_code, f"financial_health.{m}", year, v,
                    "缺失异常", "检查财务字段映射与JSON导出字段是否齐全",
                )
            elif n == 0:
                add_issue(
                    anomalies, enterprise, stock_code, f"financial_health.{m}", year, v,
                    "零值异常", "检查企业主数据映射是否错配或默认值覆盖",
                )
            if n is not None:
                history.setdefault((enterprise, f"financial_health.{m}"), []).append((year, n))

        # 2) 销量指标缺失/负数
        for m in ["sales_volume", "nev_sales_volume", "production_volume"]:
            v = ind.get(m)
            n = pnum(v)
            if n is None:
                add_issue(
                    anomalies, enterprise, stock_code, f"industry_position.{m}", year, v,
                    "缺失异常", "检查销量口径映射与导出字段，确保包含总计当期值",
                )
            elif n < 0:
                add_issue(
                    anomalies, enterprise, stock_code, f"industry_position.{m}", year, v,
                    "负值异常", "检查销量列选择是否误用同比/差值列",
                )
            if n is not None:
                history.setdefault((enterprise, f"industry_position.{m}"), []).append((year, n))

        # 3) 司法指标JSON缺失但原始存在记录
        lv = pnum(leg.get("lawsuit_count"))
        if lv is None and legal_ent_col and legal_date_col:
            sub = legal_df[legal_df[legal_ent_col].astype(str).str.contains(re.escape(enterprise), na=False)]
            yy = pd.to_datetime(sub[legal_date_col], errors="coerce").dt.year
            sub = sub[yy == year]
            if not sub.empty:
                add_issue(
                    anomalies, enterprise, stock_code, "legal_risk.lawsuit_count", year, leg.get("lawsuit_count"),
                    "缺失异常", "原始司法有记录但JSON为空，检查司法聚合与企业匹配逻辑",
                )
        for m in ["lawsuit_count", "lawsuit_total_amount"]:
            n = pnum(leg.get(m))
            if n is not None:
                history.setdefault((enterprise, f"legal_risk.{m}"), []).append((year, n))

    # 4) 跨年波动>500%
    for (enterprise, metric), vals in history.items():
        if len(vals) < 2:
            continue
        vals = sorted(vals, key=lambda x: x[0])
        for i in range(1, len(vals)):
            y0, v0 = vals[i - 1]
            y1, v1 = vals[i]
            if v0 == 0:
                continue
            change = abs(v1 - v0) / abs(v0)
            if change > 5.0:
                add_issue(
                    anomalies, enterprise, "", metric, y1, v1,
                    "跳变异常", f"较{y0}年波动{change*100:.2f}%，检查单位换算或企业归并口径",
                )

    RESULT_CSV.parent.mkdir(parents=True, exist_ok=True)
    headers = ["企业名", "证券代码", "异常指标名", "年份", "JSON中的值", "异常类型", "建议修复方向"]
    with RESULT_CSV.open("w", newline="", encoding="utf-8-sig") as fp:
        writer = csv.DictWriter(fp, fieldnames=headers)
        writer.writeheader()
        writer.writerows(anomalies)

    print(f"扫描完成：{len(files)}个JSON，识别异常{len(anomalies)}条")
    print(f"已输出：{RESULT_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

