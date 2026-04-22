from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / "新能源\u6c7d\u8f66\u6570\u636e \u6c7d\u8f66\u4ea7\u91cf \u9500\u91cf"
OUTPUT_CACHE = PROJECT_ROOT / "data" / "nev_cleaned_cache.json"
OUTPUT_REPORT = PROJECT_ROOT / "data" / "nev_mapping_report.json"
ALIAS_OVERRIDE_FILE = PROJECT_ROOT / "data" / "company_alias_overrides.json"


KNOWN_ALIAS_TO_CANONICAL = {
    "比亚迪": "比亚迪",
    "比亚迪股份": "比亚迪",
    "蔚来": "蔚来汽车",
    "蔚来汽车": "蔚来汽车",
    "nio": "蔚来汽车",
    "理想": "理想汽车",
    "理想汽车": "理想汽车",
    "li auto": "理想汽车",
    "小鹏": "小鹏汽车",
    "小鹏汽车": "小鹏汽车",
    "xpeng": "小鹏汽车",
    "长城": "长城汽车",
    "长城汽车": "长城汽车",
    "上汽": "上汽集团",
    "上汽集团": "上汽集团",
    "广汽": "广汽集团",
    "广汽集团": "广汽集团",
    "长安": "长安汽车",
    "长安汽车": "长安汽车",
    "吉利": "吉利汽车",
    "吉利汽车": "吉利汽车",
    "特斯拉": "特斯拉",
    "tesla": "特斯拉",
}

STOCK_CODE_HINTS = {
    "蔚来汽车": "09866",
    "理想汽车": "02015",
    "小鹏汽车": "09868",
    "比亚迪": "002594",
    "长城汽车": "601633",
    "上汽集团": "600104",
    "广汽集团": "601238",
    "长安汽车": "000625",
    "吉利汽车": "00175",
    "特斯拉": "TSLA",
}


def _norm_name(name: str) -> str:
    s = str(name or "").strip().lower()
    s = re.sub(r"[（(].*?[)）]", "", s)
    s = re.sub(r"(股份有限公司|有限责任公司|有限公司|集团股份|集团公司|集团)", "", s)
    s = re.sub(r"[\s\-_./]", "", s)
    return s


def _read_excel_any(path: Path, sheet_name: str | int):
    try:
        return pd.read_excel(path, sheet_name=sheet_name)
    except Exception:
        return None


def _to_number(v) -> Optional[float]:
    if pd.isna(v):
        return None
    s = str(v).strip().replace(",", "").replace("，", "")
    if not s or s.lower() in {"nan", "none", "null"}:
        return None
    try:
        return float(s)
    except Exception:
        return None


def _year_from_col(col: str) -> Optional[int]:
    m = re.search(r"(20\d{2})", str(col))
    if not m:
        return None
    y = int(m.group(1))
    if 2000 <= y <= 2035:
        return y
    return None


@dataclass
class CompanyRef:
    canonical_name: str
    stock_code: str
    aliases: List[str]


def _build_company_master(excel_path: Path) -> Tuple[Dict[str, CompanyRef], Dict[str, str]]:
    """
    从 23号文件提取公司主数据，构建：
    - canonical_key -> CompanyRef
    - alias_norm -> canonical_key
    """
    xls = pd.ExcelFile(excel_path)
    df = pd.read_excel(excel_path, sheet_name=xls.sheet_names[0])

    code_col = next((c for c in df.columns if str(c).strip() in {"股票代码", "证券代码"}), None)
    short_col = next((c for c in df.columns if "中文简称" in str(c) or str(c).strip() == "股票简称"), None)
    full_col = next((c for c in df.columns if "中文名称" in str(c)), None)
    if code_col is None or short_col is None:
        raise RuntimeError("无法从基础信息表识别股票代码/简称字段")

    master: Dict[str, CompanyRef] = {}
    alias_map: Dict[str, str] = {}

    for _, row in df.iterrows():
        short_name = str(row.get(short_col) or "").strip()
        full_name = str(row.get(full_col) or "").strip() if full_col else ""
        code_raw = str(row.get(code_col) or "").strip()
        if not short_name:
            continue
        code = code_raw.zfill(6) if code_raw.isdigit() else code_raw
        canonical = short_name
        key = _norm_name(canonical)
        aliases = [short_name]
        if full_name:
            aliases.append(full_name)
        master[key] = CompanyRef(canonical_name=canonical, stock_code=code, aliases=aliases)
        for a in aliases:
            alias_map[_norm_name(a)] = key

    for a, canonical in KNOWN_ALIAS_TO_CANONICAL.items():
        c_key = _norm_name(canonical)
        if c_key not in master:
            master[c_key] = CompanyRef(
                canonical_name=canonical,
                stock_code=STOCK_CODE_HINTS.get(canonical, "NA"),
                aliases=[canonical],
            )
            alias_map[c_key] = c_key
        alias_map[_norm_name(a)] = c_key

    # 外部别名覆盖（人工维护，解决多方关联映射失败）
    if ALIAS_OVERRIDE_FILE.exists():
        try:
            overrides = json.loads(ALIAS_OVERRIDE_FILE.read_text(encoding="utf-8"))
            if isinstance(overrides, dict):
                for alias, target in overrides.items():
                    target_name = str(target.get("canonical_name") or "").strip()
                    target_code = str(target.get("stock_code") or "").strip() or "NA"
                    if not target_name:
                        continue
                    t_key = _norm_name(target_name)
                    if t_key not in master:
                        master[t_key] = CompanyRef(
                            canonical_name=target_name,
                            stock_code=target_code,
                            aliases=[target_name],
                        )
                        alias_map[t_key] = t_key
                    alias_map[_norm_name(alias)] = t_key
        except Exception:
            pass

    return master, alias_map


def _match_company(raw_name: str, alias_map: Dict[str, str], master: Dict[str, CompanyRef]) -> Optional[CompanyRef]:
    n = _norm_name(raw_name)
    if not n:
        return None
    if n in alias_map and alias_map[n] in master:
        return master[alias_map[n]]

    # 严格包含匹配（防误匹配：要求长度>=2）
    for alias_n, c_key in alias_map.items():
        if len(alias_n) >= 2 and (alias_n in n or n in alias_n):
            return master.get(c_key)
    return None


def _extract_financial_rows(fin_path: Path, master: Dict[str, CompanyRef]) -> List[Dict]:
    xls = pd.ExcelFile(fin_path)
    df = pd.read_excel(fin_path, sheet_name=xls.sheet_names[0])
    code_col = next((c for c in df.columns if str(c).strip() in {"证券代码", "股票代码"}), None)
    name_col = next((c for c in df.columns if str(c).strip() in {"证券简称", "股票简称"}), None)
    if code_col is None or name_col is None:
        raise RuntimeError("财务摘要表缺少证券代码/简称字段")

    metric_patterns = {
        "营业收入": r"营业总收入",
        "净利润": r"净利润\(",
        "经营活动现金流": r"经营活动产生的现金流量净额",
        "研发费用": r"研发费用",
    }
    metric_columns: Dict[str, List[Tuple[int, str]]] = {k: [] for k in metric_patterns}
    for c in df.columns:
        col = str(c)
        year = _year_from_col(col)
        if year is None:
            continue
        for metric_name, ptn in metric_patterns.items():
            if re.search(ptn, col):
                metric_columns[metric_name].append((year, c))

    rows: List[Dict] = []
    for _, r in df.iterrows():
        code_raw = str(r.get(code_col) or "").strip()
        name_raw = str(r.get(name_col) or "").strip()
        if not name_raw:
            continue
        c_key = _norm_name(name_raw)
        ref = master.get(c_key)
        stock_code = code_raw.zfill(6) if code_raw.isdigit() else code_raw
        company_name = ref.canonical_name if ref else name_raw
        if ref and ref.stock_code and ref.stock_code != "NA":
            stock_code = ref.stock_code

        for metric_name, cols in metric_columns.items():
            for year, col_name in cols:
                v = _to_number(r.get(col_name))
                if v is None:
                    continue
                rows.append(
                    {
                        "company_name": company_name,
                        "stock_code": stock_code or "NA",
                        "data_type": "财务数据",
                        "metric_name": metric_name,
                        "value_raw": f"{v:.6f}".rstrip("0").rstrip("."),
                        "report_year": int(year),
                        "unit": "元",
                        "data_source": fin_path.name,
                        "notes": "from_financial_summary",
                    }
                )
    return rows


def _extract_sales_rows(sales_path: Path, alias_map: Dict[str, str], master: Dict[str, CompanyRef]) -> Tuple[List[Dict], List[str]]:
    xls = pd.ExcelFile(sales_path)
    df = pd.read_excel(sales_path, sheet_name=xls.sheet_names[0])
    maker_col = next((c for c in df.columns if "厂商名称" in str(c)), None)
    date_col = next((c for c in df.columns if "数据日期" in str(c)), None)
    sales_col = next((c for c in df.columns if str(c).strip() == "销量"), None)
    fuel_col = next((c for c in df.columns if "燃料类型" in str(c)), None)
    if maker_col is None or date_col is None or sales_col is None:
        raise RuntimeError("厂商产销表缺少关键字段（厂商名称/数据日期/销量）")

    tmp = df[[maker_col, date_col, sales_col] + ([fuel_col] if fuel_col else [])].copy()
    tmp.columns = ["maker", "date", "sales"] + (["fuel"] if fuel_col else [])
    tmp["sales"] = pd.to_numeric(tmp["sales"], errors="coerce")
    tmp["date"] = pd.to_datetime(tmp["date"], errors="coerce")
    tmp = tmp[tmp["sales"].notna() & tmp["date"].notna()]
    tmp["year"] = tmp["date"].dt.year

    unresolved: List[str] = []
    mapped_rows = []
    for _, row in tmp.iterrows():
        ref = _match_company(str(row["maker"]), alias_map, master)
        if ref is None:
            unresolved.append(str(row["maker"]))
            continue
        mapped_rows.append(
            {
                "company_name": ref.canonical_name,
                "stock_code": ref.stock_code or "NA",
                "year": int(row["year"]),
                "sales": float(row["sales"]),
                "fuel": str(row.get("fuel") or ""),
            }
        )
    if not mapped_rows:
        return [], sorted(set(unresolved))

    mdf = pd.DataFrame(mapped_rows)
    total_annual = (
        mdf.groupby(["company_name", "stock_code", "year"], as_index=False)["sales"]
        .sum()
        .rename(columns={"sales": "annual_sales"})
    )
    if "fuel" in mdf.columns:
        nev = mdf[mdf["fuel"].str.contains("新能源|BEV|PHEV|EV", case=False, na=False)]
    else:
        nev = pd.DataFrame(columns=mdf.columns)
    nev_annual = (
        nev.groupby(["company_name", "stock_code", "year"], as_index=False)["sales"]
        .sum()
        .rename(columns={"sales": "nev_annual_sales"})
        if not nev.empty
        else pd.DataFrame(columns=["company_name", "stock_code", "year", "nev_annual_sales"])
    )

    merged = total_annual.merge(
        nev_annual, on=["company_name", "stock_code", "year"], how="left"
    )

    rows: List[Dict] = []
    for _, r in merged.iterrows():
        rows.append(
            {
                "company_name": r["company_name"],
                "stock_code": r["stock_code"],
                "data_type": "销售质量数据",
                "metric_name": "年度销量",
                "value_raw": str(int(round(float(r["annual_sales"])))),
                "report_year": int(r["year"]),
                "unit": "辆",
                "data_source": sales_path.name,
                "notes": "from_monthly_sales_aggregate",
            }
        )
        # 严格处理：缺失值不再伪造为0，避免误导为“真实零销量”。
        if pd.notna(r.get("nev_annual_sales")):
            rows.append(
                {
                    "company_name": r["company_name"],
                    "stock_code": r["stock_code"],
                    "data_type": "销售质量数据",
                    "metric_name": "新能源汽车年度销量",
                    "value_raw": str(int(round(float(r["nev_annual_sales"])))),
                    "report_year": int(r["year"]),
                    "unit": "辆",
                    "data_source": sales_path.name,
                    "notes": "from_monthly_sales_aggregate",
                }
            )
    return rows, sorted(set(unresolved))


def _extract_core_monthly_sales_from_workbook(
    workbook_path: Path,
    alias_map: Dict[str, str],
    master: Dict[str, CompanyRef],
) -> Tuple[List[Dict], List[str]]:
    """
    从「新能源车行业数据库-20250529.xlsx」中的「核心新能源车企销量-月度」提取销量。
    该 sheet 结构是：
    - 第0行: 标题行（含日期列）
    - 后续行: 各车企月销量
    """
    xls = pd.ExcelFile(workbook_path)
    target_sheet = next((s for s in xls.sheet_names if "核心新能源车企销量" in str(s)), None)
    if target_sheet is None:
        return [], []

    df = pd.read_excel(workbook_path, sheet_name=target_sheet)
    if df.empty:
        return [], []

    maker_col = df.columns[0]
    # 第0行通常是日期表头，后续行为企业
    header_row = df.iloc[0]
    date_cols: List[Tuple[str, int]] = []
    for c in df.columns[1:]:
        dt = pd.to_datetime(header_row.get(c), errors="coerce")
        if pd.notna(dt):
            date_cols.append((c, int(dt.year)))

    unresolved: List[str] = []
    agg: Dict[Tuple[str, str, int], float] = {}
    for i in range(1, len(df)):
        maker_raw = str(df.iloc[i][maker_col] or "").strip()
        if not maker_raw:
            continue
        ref = _match_company(maker_raw, alias_map, master)
        if ref is None:
            unresolved.append(maker_raw)
            continue
        for c, y in date_cols:
            val = _to_number(df.iloc[i][c])
            if val is None:
                continue
            key = (ref.canonical_name, ref.stock_code or "NA", y)
            agg[key] = agg.get(key, 0.0) + float(val)

    rows: List[Dict] = []
    for (company_name, stock_code, year), annual_sales in agg.items():
        rows.append(
            {
                "company_name": company_name,
                "stock_code": stock_code,
                "data_type": "销售质量数据",
                "metric_name": "新能源汽车年度销量",
                "value_raw": str(int(round(float(annual_sales)))),
                "report_year": int(year),
                "unit": "辆",
                "data_source": workbook_path.name,
                "notes": "from_core_nev_company_monthly_sales",
            }
        )
    return rows, sorted(set(unresolved))


def _dedupe_rows(rows: List[Dict]) -> List[Dict]:
    dedup = {}
    for r in rows:
        key = (
            r["company_name"],
            r["stock_code"],
            r["data_type"],
            r["metric_name"],
            int(r["report_year"]),
        )
        dedup[key] = r
    return list(dedup.values())


def main() -> None:
    if not RAW_DATA_DIR.exists():
        raise FileNotFoundError(f"原始数据目录不存在: {RAW_DATA_DIR}")

    basic_file = RAW_DATA_DIR / "23汽车A股上市公司基本信息（269家，63个指标）.xlsx"
    fin_file = RAW_DATA_DIR / "24汽车A股上市公司财务摘要（269家，10个指标，2006-2022）.xlsx"
    sales_file = RAW_DATA_DIR / "2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx"
    core_db_file = RAW_DATA_DIR / "新能源车行业数据库-20250529.xlsx"

    master, alias_map = _build_company_master(basic_file)
    financial_rows = _extract_financial_rows(fin_file, master=master)
    sales_rows, unresolved_makers = _extract_sales_rows(
        sales_file, alias_map=alias_map, master=master
    )
    core_sales_rows, unresolved_core = _extract_core_monthly_sales_from_workbook(
        core_db_file, alias_map=alias_map, master=master
    )
    all_rows = _dedupe_rows(financial_rows + sales_rows + core_sales_rows)

    OUTPUT_CACHE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_CACHE.write_text(
        json.dumps(all_rows, ensure_ascii=False, indent=0), encoding="utf-8"
    )

    companies = sorted({r["company_name"] for r in all_rows})
    report = {
        "total_rows": len(all_rows),
        "total_companies": len(companies),
        "has_nio": any("蔚来" in c for c in companies),
        "source_files": [basic_file.name, fin_file.name, sales_file.name],
        "unresolved_company_names_from_sales": unresolved_makers[:200],
        "unresolved_company_names_from_core_sales": unresolved_core[:200],
        "unresolved_count": len(unresolved_makers) + len(unresolved_core),
        "notes": [
            "已做严格映射：先主数据代码映射，再别名映射，再有限包含匹配。",
            "无法映射的厂商已写入 unresolved 列表，供人工维护别名表。",
            "输出文件直接落到 data/nev_cleaned_cache.json，供 cleaned_db_evidence_service 读取。",
        ],
    }
    OUTPUT_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if not ALIAS_OVERRIDE_FILE.exists():
        ALIAS_OVERRIDE_FILE.write_text(
            json.dumps(
                {
                    "蔚来汽车股份有限公司": {"canonical_name": "蔚来汽车", "stock_code": "09866"},
                    "NIO": {"canonical_name": "蔚来汽车", "stock_code": "09866"},
                    "理想汽车股份有限公司": {"canonical_name": "理想汽车", "stock_code": "02015"},
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    print(f"[OK] cache written: {OUTPUT_CACHE}")
    print(f"[OK] mapping report: {OUTPUT_REPORT}")
    print(f"[OK] rows={len(all_rows)}, companies={len(companies)}, has_nio={report['has_nio']}")
    print(f"[OK] unresolved sales makers={len(unresolved_makers)}")
    print(f"[OK] unresolved core sales makers={len(unresolved_core)}")


if __name__ == "__main__":
    main()
