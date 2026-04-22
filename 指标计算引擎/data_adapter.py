from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Dict, Iterable, List

import numpy as np
import pandas as pd


# indicator_calc.py 所需宽表字段（含可选字段）
TARGET_COLUMNS = [
    "stock_code",
    "enterprise_name",
    "report_date",
    "total_assets",
    "operating_revenue",
    "operating_profit",
    "current_assets",
    "current_liability",
    "inventory",
    "net_assets",
    "accounts_receivable",
    "short_term_loan",
    "long_term_loan",
    "bonds_payable",
    "operating_cashflow",
    "capex",
    "rd_capitalized",
    "rd_total",
    "guarantee_amount",
    "pledge_ratio",
    "deducted_net_profit",
    "execution_amount",
    "dishonest_count",
    "commercial_paper_default",
    "production_volume",
    "sales_volume",
    "nev_sales_volume",
    "industry_nev_penetration",
    "recall_count",
    "prev_total_assets",
    "prev_inventory",
    "prev_accounts_receivable",
    "prev_net_assets",
]

MONEY_COLUMNS = {
    "total_assets",
    "operating_revenue",
    "operating_profit",
    "current_assets",
    "current_liability",
    "inventory",
    "net_assets",
    "accounts_receivable",
    "short_term_loan",
    "long_term_loan",
    "bonds_payable",
    "operating_cashflow",
    "capex",
    "rd_capitalized",
    "rd_total",
    "guarantee_amount",
    "deducted_net_profit",
    "prev_total_assets",
    "prev_inventory",
    "prev_accounts_receivable",
    "prev_net_assets",
}

# execution_amount 在 indicator_calc.py 里默认按“万元”做进一步识别，不在这里强制转亿
PRESERVE_EXECUTION_RAW = True

INT_COLUMNS = {
    "dishonest_count",
    "commercial_paper_default",
    "production_volume",
    "sales_volume",
    "nev_sales_volume",
    "recall_count",
}

FLOAT_COLUMNS = set(TARGET_COLUMNS) - {"stock_code", "enterprise_name", "report_date"} - INT_COLUMNS


FIELD_ALIASES: Dict[str, List[str]] = {
    "stock_code": ["stock_code", "股票代码", "证券代码", "代码", "ticker", "ts_code"],
    "enterprise_name": ["enterprise_name", "公司名称", "企业名称", "证券简称", "公司简称", "name"],
    "report_date": ["report_date", "报告期", "报告日期", "统计日期", "date"],
    "total_assets": ["total_assets", "资产总计", "总资产"],
    "operating_revenue": ["operating_revenue", "营业收入", "主营业务收入"],
    "operating_profit": ["operating_profit", "营业利润"],
    "current_assets": ["current_assets", "流动资产合计", "流动资产"],
    "current_liability": ["current_liability", "流动负债合计", "流动负债"],
    "inventory": ["inventory", "存货"],
    "net_assets": ["net_assets", "净资产", "所有者权益合计", "归母净资产", "股东权益合计"],
    "accounts_receivable": ["accounts_receivable", "应收账款", "应收款项"],
    "short_term_loan": ["short_term_loan", "短期借款"],
    "long_term_loan": ["long_term_loan", "长期借款"],
    "bonds_payable": ["bonds_payable", "应付债券"],
    "operating_cashflow": ["operating_cashflow", "经营活动现金流量净额", "经营现金流净额"],
    "capex": ["capex", "资本开支", "购建固定资产支付的现金"],
    "rd_capitalized": ["rd_capitalized", "资本化研发投入", "资本化研发支出", "研发资本化金额"],
    "rd_total": ["rd_total", "研发投入", "研发费用", "研发支出合计"],
    "guarantee_amount": ["guarantee_amount", "担保余额", "对外担保金额", "担保金额"],
    "pledge_ratio": ["pledge_ratio", "股权质押比例", "质押比例", "大股东股权质押率"],
    "deducted_net_profit": ["deducted_net_profit", "扣非净利润"],
    "execution_amount": ["execution_amount", "被执行金额", "执行标的金额"],
    "dishonest_count": ["dishonest_count", "失信次数", "失信被执行人次数", "失信记录数"],
    "commercial_paper_default": [
        "commercial_paper_default",
        "商票逾期次数",
        "商业承兑汇票逾期次数",
        "商票违约次数",
    ],
    "production_volume": ["production_volume", "产量", "汽车产量", "整车产量", "当期产量"],
    "sales_volume": ["sales_volume", "销量", "汽车销量", "整车销量", "当期销量"],
    "nev_sales_volume": ["nev_sales_volume", "新能源汽车销量", "新能源销量", "新能源车销量"],
    "industry_nev_penetration": ["industry_nev_penetration", "行业新能源渗透率", "行业nev渗透率", "行业新能源占比"],
    "recall_count": ["recall_count", "召回次数", "车辆召回次数", "召回批次"],
    "prev_total_assets": ["prev_total_assets", "上期总资产", "期初总资产"],
    "prev_inventory": ["prev_inventory", "上期存货", "期初存货"],
    "prev_accounts_receivable": ["prev_accounts_receivable", "上期应收账款", "期初应收账款"],
    "prev_net_assets": ["prev_net_assets", "上期净资产", "期初净资产"],
}


def _normalize_text(text: str) -> str:
    text = str(text).strip().lower()
    return re.sub(r"[\s\-_()/（）【】\[\]：:,.，。]", "", text)


def _unit_factor_to_yi(col_name: str, assume_unit: str = "auto") -> float:
    name = str(col_name)
    if assume_unit in {"yuan", "wan_yuan", "yi_yuan"}:
        return {"yuan": 1e8, "wan_yuan": 1e4, "yi_yuan": 1.0}[assume_unit]

    # 自动识别优先看列名中的单位
    if "亿元" in name or "(亿)" in name or "（亿）" in name:
        return 1.0
    if "万元" in name or "(万)" in name or "（万）" in name:
        return 1e4
    if "千元" in name:
        return 1e5
    if "元" in name:
        return 1e8
    return 1.0


def _coerce_numeric(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    cleaned = (
        series.astype(str)
        .str.replace(",", "", regex=False)
        .str.replace("，", "", regex=False)
        .str.replace("%", "", regex=False)
        .str.strip()
    )
    cleaned = cleaned.replace({"": np.nan, "nan": np.nan, "None": np.nan, "null": np.nan})
    return pd.to_numeric(cleaned, errors="coerce")


def _smart_column_pick(df: pd.DataFrame, aliases: Iterable[str]) -> str | None:
    normalized_to_raw = {_normalize_text(c): c for c in df.columns}
    for alias in aliases:
        if alias in df.columns:
            return alias
        normalized_alias = _normalize_text(alias)
        if normalized_alias in normalized_to_raw:
            return normalized_to_raw[normalized_alias]

    # 兜底：部分匹配
    normalized_cols = [(_normalize_text(c), c) for c in df.columns]
    for alias in aliases:
        key = _normalize_text(alias)
        for norm_col, raw_col in normalized_cols:
            if key and key in norm_col:
                return raw_col
    return None


def _read_excel_auto(path: Path) -> pd.DataFrame:
    # 优先读取首个非空sheet，兼容 xls/xlsx
    sheets = pd.read_excel(path, sheet_name=None)
    for _, frame in sheets.items():
        if frame is not None and not frame.empty:
            return frame
    return pd.DataFrame()


def _read_many_tabular_from_dir(input_dir: Path) -> pd.DataFrame:
    files = sorted(
        [p for p in input_dir.rglob("*") if p.suffix.lower() in {".csv", ".xls", ".xlsx"}]
    )
    if not files:
        raise FileNotFoundError(f"未找到CSV/XLS/XLSX文件: {input_dir}")
    frames = []
    for path in files:
        try:
            if path.suffix.lower() == ".csv":
                try:
                    frame = pd.read_csv(path, encoding="utf-8-sig")
                except UnicodeDecodeError:
                    frame = pd.read_csv(path, encoding="gbk")
            else:
                frame = _read_excel_auto(path)
            if frame is not None and not frame.empty:
                frames.append(frame)
        except Exception:
            # 单个文件异常不影响全量处理
            continue
    if not frames:
        raise ValueError(f"目录下表格文件均不可读取: {input_dir}")
    return pd.concat(frames, ignore_index=True, sort=False)


def _ensure_report_date(df: pd.DataFrame) -> pd.Series:
    s = df["report_date"].copy()
    dt = pd.to_datetime(s, errors="coerce")
    # 兼容年份数据（如 2024）
    year_mask = dt.isna()
    if year_mask.any():
        year_num = pd.to_numeric(s, errors="coerce")
        dt.loc[year_mask] = pd.to_datetime(year_num, format="%Y", errors="coerce")
    return dt.dt.strftime("%Y-%m-%d")


def _adapt_main_financial_df(df_raw: pd.DataFrame, assume_unit: str) -> pd.DataFrame:
    out = pd.DataFrame(index=df_raw.index)
    used_columns: Dict[str, str] = {}

    for target in TARGET_COLUMNS:
        picked = _smart_column_pick(df_raw, FIELD_ALIASES.get(target, [target]))
        if picked is not None:
            used_columns[target] = picked
            out[target] = df_raw[picked]
        else:
            out[target] = np.nan

    # 基础字段修正
    out["stock_code"] = out["stock_code"].astype(str).str.strip()
    out["enterprise_name"] = out["enterprise_name"].astype(str).str.strip()
    out["report_date"] = _ensure_report_date(out)

    # 数值字段转换
    for col in FLOAT_COLUMNS | INT_COLUMNS:
        out[col] = _coerce_numeric(out[col])

    # 百分比口径统一（pledge_ratio / industry_nev_penetration 若在 0~1 之间则转成百分制）
    for pct_col in ["pledge_ratio", "industry_nev_penetration"]:
        s = out[pct_col]
        valid = s.dropna()
        if not valid.empty and (valid.max() <= 1.0):
            out[pct_col] = s * 100

    # 金额字段统一转“亿元”
    for target in MONEY_COLUMNS:
        raw_col = used_columns.get(target, target)
        factor = _unit_factor_to_yi(raw_col, assume_unit=assume_unit)
        out[target] = out[target] / factor

    # execution_amount 保留原值（通常后续在 indicator_calc 按万元/元推断）
    if not PRESERVE_EXECUTION_RAW and "execution_amount" in out.columns:
        raw_col = used_columns.get("execution_amount", "execution_amount")
        factor = _unit_factor_to_yi(raw_col, assume_unit=assume_unit)
        out["execution_amount"] = out["execution_amount"] / factor

    # 计数字段取整
    for col in INT_COLUMNS:
        out[col] = out[col].fillna(0).round().astype("Int64")

    # 关键字段过滤
    out = out[out["stock_code"].notna() & out["enterprise_name"].notna()]
    out = out[out["report_date"].notna()]

    # 去重：同股票+报告期保留最后一条
    out = out.sort_values(["stock_code", "report_date"]).drop_duplicates(
        subset=["stock_code", "report_date"], keep="last"
    )
    return out[TARGET_COLUMNS]


def _merge_supply_side(
    base_df: pd.DataFrame,
    production_dir: Path | None,
    sales_dir: Path | None,
) -> pd.DataFrame:
    result = base_df.copy()

    merge_sources: List[pd.DataFrame] = []
    for folder in [production_dir, sales_dir]:
        if folder is None:
            continue
        if not folder.exists():
            continue
        raw = _read_many_tabular_from_dir(folder)
        tmp = pd.DataFrame(index=raw.index)
        for col in ["stock_code", "enterprise_name", "report_date", "production_volume", "sales_volume", "nev_sales_volume"]:
            picked = _smart_column_pick(raw, FIELD_ALIASES.get(col, [col]))
            tmp[col] = raw[picked] if picked is not None else np.nan
        tmp["report_date"] = _ensure_report_date(tmp)
        for c in ["production_volume", "sales_volume", "nev_sales_volume"]:
            tmp[c] = _coerce_numeric(tmp[c])
        merge_sources.append(tmp)

    if not merge_sources:
        return result

    side = pd.concat(merge_sources, ignore_index=True, sort=False)
    side = side.sort_values(["stock_code", "report_date"]).drop_duplicates(
        subset=["stock_code", "report_date"], keep="last"
    )
    side_cols = ["stock_code", "report_date", "production_volume", "sales_volume", "nev_sales_volume"]
    side = side[side_cols]

    result = result.merge(side, on=["stock_code", "report_date"], how="left", suffixes=("", "_side"))
    for c in ["production_volume", "sales_volume", "nev_sales_volume"]:
        side_col = f"{c}_side"
        result[c] = result[c].fillna(result[side_col])
        result = result.drop(columns=[side_col])
    return result


def run_adapter(
    financial_input: Path,
    output_parquet: Path,
    production_dir: Path | None = None,
    sales_dir: Path | None = None,
    assume_money_unit: str = "auto",
) -> None:
    if financial_input.is_dir():
        raw = _read_many_tabular_from_dir(financial_input)
    else:
        suffix = financial_input.suffix.lower()
        if suffix == ".csv":
            raw = pd.read_csv(financial_input, encoding="utf-8-sig")
        elif suffix in {".xls", ".xlsx"}:
            raw = _read_excel_auto(financial_input)
        else:
            raise ValueError(f"不支持的输入文件格式: {financial_input}")

    adapted = _adapt_main_financial_df(raw, assume_unit=assume_money_unit)
    adapted = _merge_supply_side(adapted, production_dir=production_dir, sales_dir=sales_dir)

    output_parquet.parent.mkdir(parents=True, exist_ok=True)
    adapted.to_parquet(output_parquet, index=False)

    print(f"[OK] 输出完成: {output_parquet}")
    print(f"[OK] 行数: {len(adapted)}，企业数: {adapted['stock_code'].nunique()}")
    print("[OK] 金额字段已统一为亿元（execution_amount 按原值保留）")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="适配266家车企财务CSV到 indicator_calc.py 标准宽表并输出 Parquet"
    )
    parser.add_argument(
        "--financial-input",
        required=True,
        help="财务CSV文件或目录路径（可递归读取多个CSV）",
    )
    parser.add_argument(
        "--production-dir",
        default="",
        help="汽车产量目录（可选，CSV可递归读取）",
    )
    parser.add_argument(
        "--sales-dir",
        default="",
        help="销量目录（可选，CSV可递归读取）",
    )
    parser.add_argument(
        "--output",
        default=str(Path(__file__).resolve().parent / "merged_data" / "enterprise_wide.parquet"),
        help="输出Parquet路径",
    )
    parser.add_argument(
        "--assume-money-unit",
        choices=["auto", "yuan", "wan_yuan", "yi_yuan"],
        default="auto",
        help="金额单位假设（auto按列名识别）",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    run_adapter(
        financial_input=Path(args.financial_input),
        production_dir=Path(args.production_dir) if args.production_dir else None,
        sales_dir=Path(args.sales_dir) if args.sales_dir else None,
        output_parquet=Path(args.output),
        assume_money_unit=args.assume_money_unit,
    )


if __name__ == "__main__":
    main()
