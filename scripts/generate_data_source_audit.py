import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.core.config import settings


KEYWORD_TO_METRIC = {
    "营业总收入": "revenue",
    "营业收入": "revenue",
    "净利润": "net_profit",
    "总资产": "total_assets",
    "资产总计": "total_assets",
    "净资产收益率": "roe",
    "ROE": "roe",
    "流动比率": "current_ratio",
    "速动比率": "quick_ratio",
    "资产负债率": "debt_asset_ratio",
    "销量": "sales_volume",
    "产量": "production_volume",
    "新能源": "nev_related",
    "专利": "patent_count",
    "充电桩": "charging_pile_count",
    "诉讼": "lawsuit_count",
    "仲裁": "lawsuit_count",
    "失信": "dishonest_count",
}


def detect_unit_rows(df_raw: pd.DataFrame) -> List[str]:
    units = []
    top = df_raw.head(5).fillna("").astype(str)
    for i in range(len(top)):
        row_text = " | ".join(top.iloc[i].tolist())
        if any(k in row_text for k in ("单位", "元", "万元", "亿元", "%", "辆")):
            units.append(f"第{i+1}行: {row_text[:200]}")
    return units[:3]


def collect_candidate_columns(columns: List[str]) -> List[Tuple[str, str]]:
    hits: List[Tuple[str, str]] = []
    for c in columns:
        c_text = str(c)
        for kw, metric in KEYWORD_TO_METRIC.items():
            if kw in c_text:
                hits.append((c_text, metric))
                break
    seen = set()
    out = []
    for h in hits:
        if h not in seen:
            out.append(h)
            seen.add(h)
    return out


def format_sample_table(df_raw: pd.DataFrame) -> str:
    sample = df_raw.head(5).fillna("").astype(str)
    col_count = min(8, sample.shape[1])
    sample = sample.iloc[:, :col_count]
    headers = [f"列{i+1}" for i in range(col_count)]
    lines = []
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("|" + "|".join(["-----"] * col_count) + "|")
    for _, row in sample.iterrows():
        vals = [str(v).replace("\n", " ")[:80] for v in row.tolist()]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def read_sheets(file_path: Path) -> Dict[str, pd.DataFrame]:
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        return {"CSV": pd.read_csv(file_path, header=None, dtype=str, encoding="utf-8", low_memory=False)}
    engine = None
    if suffix == ".xls":
        engine = "xlrd"
    return pd.read_excel(file_path, sheet_name=None, header=None, dtype=str, engine=engine)


def main() -> None:
    root = Path(settings.NEW_DATA_ROOT_DIR).resolve()
    files = sorted(
        [*root.glob("*.xlsx"), *root.glob("*.xls"), *root.glob("*.csv")],
        key=lambda p: p.name,
    )
    total_sheets = 0
    domain_hits = {
        "financial": set(),
        "sales": set(),
        "legal": set(),
    }
    report: List[str] = []
    report.append("# 新数据源字段审计报告")
    report.append("")
    report.append("## 审计概况")
    report.append(f"- 数据根目录：`{root}`")
    report.append(f"- 审计文件数：{len(files)}")
    report.append(f"- 总工作表数：待统计")
    report.append(f"- 审计时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("")
    report.append("## 文件审计详情")
    report.append("")

    for idx, file_path in enumerate(files, start=1):
        report.append(f"### {idx}. 文件名：{file_path.name}")
        try:
            sheets = read_sheets(file_path)
        except Exception as e:
            report.append(f"- 读取失败：`{e}`")
            report.append("")
            continue
        total_sheets += len(sheets)
        for sheet_name, df_raw in sheets.items():
            rows, cols = df_raw.shape
            report.append(f"#### Sheet: {sheet_name}")
            report.append(f"- 行数：{rows}，列数：{cols}")
            units = detect_unit_rows(df_raw)
            if units:
                report.append("- 潜在单位行：")
                for u in units:
                    report.append(f"  - {u}")
            else:
                report.append("- 潜在单位行：未明显识别")

            # 以第一行当表头尝试识别关键列
            first_row_cols = [str(x) for x in df_raw.head(1).fillna("").iloc[0].tolist()] if rows > 0 else []
            candidates = collect_candidate_columns(first_row_cols)
            if not candidates and rows > 1:
                second_row_cols = [str(x) for x in df_raw.iloc[1].fillna("").tolist()]
                candidates = collect_candidate_columns(second_row_cols)

            report.append("- 前5行样例数据：")
            report.append(format_sample_table(df_raw))
            report.append("- 潜在关键列映射建议：")
            if candidates:
                for col, metric in candidates[:12]:
                    report.append(f"  - `{col}` → 可能映射到 `{metric}`")
                    if metric in {"revenue", "net_profit", "total_assets", "roe", "current_ratio", "quick_ratio", "debt_asset_ratio"}:
                        domain_hits["financial"].add(file_path.name)
                    if metric in {"sales_volume", "production_volume", "nev_related"}:
                        domain_hits["sales"].add(file_path.name)
                    if metric in {"lawsuit_count", "dishonest_count"}:
                        domain_hits["legal"].add(file_path.name)
            else:
                report.append("  - 未识别到明显关键列（可能为多行表头或口径说明页）")
            report.append("")

    report[5] = f"- 总工作表数：{total_sheets}"
    report.append("## 全局映射建议总结")
    report.append(f"- 财务绝对值指标（营收、净利润等）主要分布在：{', '.join(sorted(domain_hits['financial'])) or '未自动识别'}。")
    report.append(f"- 财务比率指标（流动比率、ROE等）主要分布在：{', '.join(sorted(domain_hits['financial'])) or '未自动识别'}。")
    report.append(f"- 销量数据主要分布在：{', '.join(sorted(domain_hits['sales'])) or '未自动识别'}。")
    report.append(f"- 司法数据主要分布在：{', '.join(sorted(domain_hits['legal'])) or '未自动识别'}。")
    report.append("- 建议的单位处理逻辑：优先从表头/单位行抽取单位；金额类统一换算为元（必要时派生亿元展示），比例类统一为0-1数值并在展示层转百分比。")
    report.append("")
    report.append("## 需要人工确认的歧义点")
    report.append("- 文件中列名“营业收入”和“营业总收入”是否统一口径。")
    report.append("- 多行表头（特别是年度展开列）中单位继承关系需人工确认。")
    report.append("- `.xls` 文件若存在编码或样式异常，建议人工抽检关键sheet。")

    out_path = BASE_DIR / "docs" / "data_source_audit.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(report), encoding="utf-8")
    print(str(out_path))
    print(f"files={len(files)}, sheets={total_sheets}")


if __name__ == "__main__":
    main()
