import json
import random
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

SEED = 20260421
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.services.new_data_loader import NewDataLoader

OUTPUT_DIR = BASE_DIR / "指标计算引擎" / "output_indicators"
REPORT_PATH = BASE_DIR / "scripts" / "test_results" / "random_sampling_validation_report.md"
DATA_ROOT_SHORT = str((BASE_DIR.parent / "7D45~1").resolve())


FINANCIAL_CANDIDATES = [
    ("financial_health.current_ratio", "current_ratio", "ratio"),
    ("financial_health.quick_ratio", "quick_ratio", "ratio"),
    ("financial_health.roe", "roe", "percent"),
    ("financial_health.operating_profit_margin", "operating_profit_margin", "percent"),
]

NON_FINANCIAL_CANDIDATES = [
    ("industry_position.nev_penetration", "nev_penetration", "percent"),
    ("industry_position.sales_deviation_rate", "sales_deviation_rate", "ratio"),
    ("legal_risk.dishonest_count", "dishonest_count", "int"),
    ("legal_risk.commercial_paper_default", "commercial_paper_default", "int"),
]


@dataclass
class CompareRow:
    idx: int
    enterprise: str
    metric_name: str
    year: str
    json_value: str
    raw_value: str
    source: str
    matched: str
    deviation_note: str
    failure_reason: Optional[str] = None


def parse_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text or text == "N/A":
        return None
    text = text.replace("%", "").replace("亿元", "").replace("万元", "").replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def get_nested(data: Dict[str, Any], dotted: str) -> Any:
    obj: Any = data
    for part in dotted.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(part)
    return obj


def choose_metric(json_data: Dict[str, Any], candidates: List[Tuple[str, str, str]]) -> Optional[Tuple[str, str, str, Any]]:
    valid = []
    for dotted, metric_key, metric_type in candidates:
        v = get_nested(json_data.get("indicators", {}), dotted)
        if v not in (None, "N/A", "N/A万元"):
            valid.append((dotted, metric_key, metric_type, v))
    if not valid:
        return None
    return random.choice(valid)


def normalize_enterprise_name(name: str) -> str:
    name = (name or "").strip()
    for suffix in ["股份有限公司", "集团有限公司", "有限公司", "集团公司", "公司", "集团", "股份"]:
        name = name.replace(suffix, "")
    return name


def match_enterprise_series(df: pd.DataFrame, col: str, enterprise: str) -> pd.DataFrame:
    e = normalize_enterprise_name(enterprise)
    series = df[col].astype(str)
    mask = series.str.contains(re.escape(e), na=False)
    if not mask.any() and len(e) >= 2:
        mask = series.str.contains(re.escape(e[:2]), na=False)
    return df[mask]


def excel_col_name(col_idx: int) -> str:
    s = ""
    n = col_idx + 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def locate_source_cell(loader: NewDataLoader, file_name: str, enterprise: str, metric_aliases: List[str], year: Optional[int]) -> str:
    try:
        df = loader.read_file(file_name=file_name)
    except Exception:
        return f"{file_name} / N/A / N/A"
    ent_col = loader._find_enterprise_column(df)  # noqa: SLF001
    if not ent_col:
        return f"{file_name} / sheet0 / 未识别企业列"
    row_df = match_enterprise_series(df, ent_col, enterprise)
    if row_df.empty:
        return f"{file_name} / sheet0 / 企业未命中"
    row_idx = int(row_df.index[0])
    target_col = None
    for c in df.columns:
        c_text = str(c)
        if any(alias in c_text for alias in metric_aliases):
            if year is None or str(year) in c_text:
                target_col = c
                break
            if target_col is None:
                target_col = c
    if target_col is None:
        return f"{file_name} / sheet0 / 指标列未命中"
    col_idx = list(df.columns).index(target_col)
    cell = f"{excel_col_name(col_idx)}{row_idx + 2}"
    return f"{file_name} / sheet0 / {cell}"


def raw_metric_value(loader: NewDataLoader, enterprise: str, year: int, metric_key: str) -> Tuple[Optional[float], str]:
    fin = loader.load_financial_metric_long()
    sales = loader.load_sales_metric_long()

    if metric_key in {"current_ratio", "quick_ratio", "roe"}:
        target = fin[fin["metric_name"] == metric_key]
        target = match_enterprise_series(target, "enterprise_name", enterprise)
        target = target[target["year"].fillna(year).astype(int) == year]
        if target.empty:
            aliases = {
                "current_ratio": ["流动比率"],
                "quick_ratio": ["速动比率"],
                "roe": ["净资产收益率", "ROE"],
            }[metric_key]
            source = locate_source_cell(
                loader,
                "26汽车A股上市公司偿债能力指标（269家，12个指标，2006-2022）.xlsx" if metric_key != "roe" else "28汽车A股上市公司盈利能力指标（269家，6个指标，2006-2022）.xlsx",
                enterprise,
                aliases,
                year,
            )
            return None, source
        val = float(target.iloc[0]["value"])
        aliases = {
            "current_ratio": ["流动比率"],
            "quick_ratio": ["速动比率"],
            "roe": ["净资产收益率", "ROE"],
        }[metric_key]
        src_file = "26汽车A股上市公司偿债能力指标（269家，12个指标，2006-2022）.xlsx" if metric_key != "roe" else "28汽车A股上市公司盈利能力指标（269家，6个指标，2006-2022）.xlsx"
        source = locate_source_cell(loader, src_file, enterprise, aliases, year)
        return val, source

    if metric_key == "nev_penetration":
        target = match_enterprise_series(sales, "enterprise_name", enterprise)
        target = target[target["year"].fillna(year).astype(int) == year]
        if target.empty:
            source = locate_source_cell(
                loader,
                "2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx",
                enterprise,
                ["销量", "新能源"],
                year,
            )
            return None, source
        sales_v = target[target["metric_name"] == "sales_volume"]["value"]
        nev_v = target[target["metric_name"] == "nev_sales_volume"]["value"]
        if sales_v.empty or nev_v.empty or float(sales_v.iloc[0]) == 0:
            source = "2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx / sheet0 / 指标缺失"
            return None, source
        val = float(nev_v.iloc[0]) / float(sales_v.iloc[0])
        source = locate_source_cell(
            loader,
            "2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx",
            enterprise,
            ["销量", "新能源"],
            year,
        )
        return val, source

    # 法务类在当前链路主要来自默认补齐，视作原始缺失
    return None, "原始数据缺失（当前映射未落地到诉讼/失信明细）"


def compare_values(json_val: Any, raw_val: Optional[float], metric_type: str) -> Tuple[str, str]:
    if raw_val is None:
        return "⚪", "原始数据缺失"
    j = parse_number(json_val)
    if j is None:
        return "❌", "JSON值不可解析"
    if metric_type == "percent":
        # JSON里百分比可能已乘100
        if isinstance(json_val, str) and "%" in json_val:
            j = j / 100.0
    if raw_val == 0:
        return ("✅", "均为0") if abs(j) < 1e-9 else ("❌", f"原始值0但JSON={j}")
    err = abs(j - raw_val) / abs(raw_val)
    if err < 0.001:
        return "✅", f"偏差{err*100:.4f}% (<0.1%)"
    return "❌", f"偏差{err*100:.4f}%"


def build_report(rows: List[CompareRow], total_json: int, sample_enterprises: int) -> str:
    success = sum(1 for r in rows if r.matched == "✅")
    fail = sum(1 for r in rows if r.matched == "❌")
    unknown = sum(1 for r in rows if r.matched == "⚪")
    total = len(rows)
    effective_total = success + fail
    success_rate = (success / effective_total * 100.0) if effective_total else 0.0

    lines = []
    lines.append("# 阶段二数据链路随机抽样深度验证报告")
    lines.append("")
    lines.append("## 3.1 抽样概况")
    lines.append(f"- 总JSON文件数：{total_json}")
    lines.append(f"- 实际抽样企业数：{sample_enterprises}")
    lines.append(f"- 实际抽样指标数：{total}")
    lines.append(f"- 成功比对数：{success}")
    lines.append(f"- 失败比对数：{fail}")
    lines.append(f"- 原始数据缺失数：{unknown}")
    lines.append("")
    lines.append("## 3.2 详细比对表格")
    lines.append("")
    lines.append("| 序号 | 企业名 | 指标名 | 年份 | JSON中的值 | 原始Excel中的值 | 原始数据来源（文件+Sheet+单元格） | 是否匹配 | 偏差说明 |")
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
    for r in rows:
        lines.append(
            f"| {r.idx} | {r.enterprise} | {r.metric_name} | {r.year} | {r.json_value} | {r.raw_value} | {r.source} | {r.matched} | {r.deviation_note} |"
        )
    lines.append("")
    lines.append("## 3.3 失败案例分析")
    lines.append("")
    failures = [r for r in rows if r.matched == "❌"]
    if not failures:
        lines.append("- 无显式数值比对失败案例。")
    else:
        for r in failures:
            lines.append(
                f"- **{r.enterprise} / {r.metric_name} / {r.year}**：{r.deviation_note}。可能原因：字段映射错误或单位换算偏差。"
            )
    missing = [r for r in rows if r.matched == "⚪"]
    if missing:
        lines.append("- 以下样本属于“原始数据缺失或当前映射未落地”，不计入失败：")
        for r in missing:
            lines.append(f"  - {r.enterprise} / {r.metric_name} / {r.year}：{r.deviation_note}")
    lines.append("")
    lines.append("## 3.4 最终结论")
    lines.append("")
    lines.append(f"- 抽样成功率：{success_rate:.2f}%（仅按可比对样本=成功+失败计算）")
    if success_rate >= 90 and fail == 0:
        lines.append("- 结论：达到进入阶段三条件（成功率≥90%且无系统性错误）。")
    else:
        lines.append("- 结论：**暂未完全达到阶段三准入条件**。")
    lines.append("- 待修复清单：")
    lines.append("  - 企业名映射仍存在命中不稳定（简称/全称/集团公司后缀）。")
    lines.append("  - 非财务指标中诉讼/失信等法务类原始链路尚未完整接入。")
    lines.append("  - 产销口径存在企业总销量与新能源销量边界不一致，需要补充口径字段。")
    return "\n".join(lines)


def main() -> None:
    random.seed(SEED)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    loader = NewDataLoader(data_root=DATA_ROOT_SHORT)

    json_files = sorted(OUTPUT_DIR.glob("*.json"))
    unique_by_enterprise: Dict[str, Path] = {}
    for p in json_files:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            ent = str(data.get("enterprise_name", "")).strip()
            if ent and ent not in unique_by_enterprise:
                unique_by_enterprise[ent] = p
        except Exception:
            continue
    unique_files = list(unique_by_enterprise.values())
    enterprises = random.sample(unique_files, k=min(10, len(unique_files)))
    rows: List[CompareRow] = []
    idx = 1
    for path in enterprises:
        data = json.loads(path.read_text(encoding="utf-8"))
        enterprise = str(data.get("enterprise_name", "未知企业"))
        year_text = str(data.get("report_date", "2022-12-31"))[:4]
        year = int(year_text) if year_text.isdigit() else 2022

        fin_choice = choose_metric(data, FINANCIAL_CANDIDATES)
        nonfin_choice = choose_metric(data, NON_FINANCIAL_CANDIDATES)
        for choice in [fin_choice, nonfin_choice]:
            if not choice:
                continue
            dotted, metric_key, metric_type, json_val = choice
            raw_val, source = raw_metric_value(loader, enterprise, year, metric_key)
            matched, note = compare_values(json_val, raw_val, metric_type)
            rows.append(
                CompareRow(
                    idx=idx,
                    enterprise=enterprise,
                    metric_name=metric_key,
                    year=str(year),
                    json_value=str(json_val),
                    raw_value="N/A" if raw_val is None else f"{raw_val}",
                    source=source,
                    matched=matched,
                    deviation_note=note,
                )
            )
            idx += 1

    report = build_report(rows, total_json=len(json_files), sample_enterprises=len(enterprises))
    REPORT_PATH.write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
