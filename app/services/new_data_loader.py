from __future__ import annotations

import re
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from app.core.config import settings

logger = logging.getLogger(__name__)

class NewDataLoader:
    def __init__(self, data_root: Optional[str] = None) -> None:
        self.data_root = Path(data_root or settings.NEW_DATA_ROOT_DIR).expanduser().resolve()
        self._file_cache: Dict[str, pd.DataFrame] = {}
        self.file_entity_mapping: Dict[str, str] = {
            "23汽车A股上市公司基本信息（269家，63个指标）.xlsx": "enterprise_profile",
            "24汽车A股上市公司财务摘要（269家，10个指标，2006-2022）.xlsx": "enterprise_financial_metric",
            "26汽车A股上市公司偿债能力指标（269家，12个指标，2006-2022）.xlsx": "enterprise_financial_metric",
            "2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx": "industry_sales_metric",
            "31汽车上市公司诉讼仲裁数据(200308-202303).xlsx": "enterprise_legal_metric",
        }
        self.SALES_ENTERPRISE_ALIAS: Dict[str, str] = {
            "比亚迪": "比亚迪股份公司",
            "长城汽车": "长城汽车股份有限公司",
            "蔚来": "蔚来汽车",
            "上汽集团": "上海汽车集团股份公司(集团)",
            "江淮汽车": "安徽江淮汽车集团股份有限公司",
            "江铃汽车": "江铃汽车股份有限公司",
            "海马汽车": "海马汽车公司",
            "中通客车": "中通客车股份公司",
            "万向集团": "万向集团公司",
        }
        self.ENTERPRISE_STANDARD_MAP: Dict[str, str] = {}
        self.ENTERPRISE_CODE_MAP: Dict[str, str] = {}
        self._build_enterprise_master_map()

    def list_supported_files(self) -> List[str]:
        return sorted(self.file_entity_mapping.keys())

    def resolve_file_path(self, file_name: str) -> Path:
        p = self.data_root / file_name
        if p.exists():
            return p
        for c in self.data_root.rglob(file_name):
            if c.is_file():
                return c
        raise FileNotFoundError(file_name)

    def read_file(self, file_name: str, sheet_name: Optional[str] = None, use_cache: bool = True) -> pd.DataFrame:
        key = f"{file_name}::{sheet_name or 0}"
        if use_cache and key in self._file_cache:
            return self._file_cache[key].copy()
        path = self.resolve_file_path(file_name)
        if path.suffix.lower() == ".csv":
            df = pd.read_csv(path, dtype=str, encoding="utf-8", low_memory=False)
        else:
            engine = "xlrd" if path.suffix.lower() == ".xls" else None
            df = pd.read_excel(path, sheet_name=sheet_name or 0, dtype=str, engine=engine)
        if use_cache:
            self._file_cache[key] = df.copy()
        return df

    @staticmethod
    def _norm_ent(name: str) -> str:
        x = (name or "").strip()
        for suf in ["股份有限公司", "集团有限公司", "有限公司", "集团公司", "公司", "股份", "集团"]:
            x = x.replace(suf, "")
        return x

    def _build_enterprise_master_map(self) -> None:
        basic_file = "23汽车A股上市公司基本信息（269家，63个指标）.xlsx"
        try:
            basic = self.read_file(basic_file)
        except Exception as exc:
            logger.warning(f"构建企业主数据映射失败，无法读取基本信息文件: {exc}")
            return

        code_col = next((c for c in basic.columns if "证券代码" in str(c) or "股票代码" in str(c)), None)
        short_col = next((c for c in basic.columns if "证券简称" in str(c) or "公司简称" in str(c)), None)
        full_col = next((c for c in basic.columns if "公司中文名称" in str(c) or "公司名称" in str(c)), None)
        if short_col is None:
            logger.warning("构建企业主数据映射失败，未找到证券简称列")
            return

        for _, row in basic.iterrows():
            std = str(row.get(short_col, "")).strip()
            if not std or std == "nan":
                continue
            code = str(row.get(code_col, "")).strip() if code_col else ""
            full = str(row.get(full_col, "")).strip() if full_col else ""
            candidates = {std, self._norm_ent(std)}
            if full and full != "nan":
                candidates.update({full, self._norm_ent(full)})
            if std.endswith("集团"):
                candidates.add(std.replace("集团", ""))
            if "汽车" in std:
                candidates.add(std.replace("汽车", ""))
            for key in candidates:
                if key:
                    self.ENTERPRISE_STANDARD_MAP[key] = std
            if code and code != "nan":
                self.ENTERPRISE_CODE_MAP[std] = code

        for alias, raw_name in self.SALES_ENTERPRISE_ALIAS.items():
            std = self.ENTERPRISE_STANDARD_MAP.get(alias) or self.ENTERPRISE_STANDARD_MAP.get(self._norm_ent(alias)) or alias
            self.ENTERPRISE_STANDARD_MAP[alias] = std
            self.ENTERPRISE_STANDARD_MAP[self._norm_ent(alias)] = std
            self.ENTERPRISE_STANDARD_MAP[raw_name] = std
            self.ENTERPRISE_STANDARD_MAP[self._norm_ent(raw_name)] = std

    def _to_standard_enterprise(self, name: str) -> str:
        text = (name or "").strip()
        if not text or text == "nan":
            return ""
        if "上汽" in text and "上汽集团" in set(self.ENTERPRISE_STANDARD_MAP.values()):
            return "上汽集团"
        exact = self.ENTERPRISE_STANDARD_MAP.get(text) or self.ENTERPRISE_STANDARD_MAP.get(self._norm_ent(text))
        if exact:
            return exact
        # 回退模糊归并：原始厂商名包含上市主体名时归并到标准简称
        norm_text = self._norm_ent(text)
        candidates = []
        for std in set(self.ENTERPRISE_STANDARD_MAP.values()):
            norm_std = self._norm_ent(std)
            if not norm_std:
                continue
            if norm_std in norm_text or norm_text in norm_std:
                candidates.append((len(norm_std), std))
        if candidates:
            # 优先更具体的主体名
            candidates.sort(reverse=True)
            return candidates[0][1]
        return text

    @staticmethod
    def _to_number(v: Any) -> Optional[float]:
        if v is None or pd.isna(v):
            return None
        s = str(v).strip().replace(",", "").replace("，", "")
        if not s or s in {"--", "-", "nan", "N/A"}:
            return None
        s = s.strip("()")
        try:
            return float(s)
        except ValueError:
            return None

    @staticmethod
    def _extract_year(col: str) -> Optional[int]:
        m = re.search(r"(19|20)\d{2}", str(col))
        return int(m.group(0)) if m else None

    @staticmethod
    def _extract_unit(col: str) -> str:
        text = str(col)
        m = re.search(r"\[单位\]\s*([^\[\]\n\r]+)", text)
        if m:
            return m.group(1).strip()
        if "亿元" in text:
            return "亿元"
        if "万元" in text:
            return "万元"
        if "元" in text:
            return "元"
        if "%" in text:
            return "%"
        if "辆" in text:
            return "辆"
        return ""

    @staticmethod
    def _unit_to_yiyuan(value: float, unit: str) -> float:
        if unit in {"", "亿元"}:
            return value
        if "万元" in unit:
            return value / 10000.0
        if "元" in unit:
            return value / 100000000.0
        return value

    def _find_enterprise_col(self, df: pd.DataFrame) -> Optional[str]:
        for c in df.columns:
            t = str(c)
            if any(k in t for k in ["企业", "公司", "证券简称", "厂商"]):
                return c
        return None

    def _extract_financial_absolute(self) -> pd.DataFrame:
        file_name = "24汽车A股上市公司财务摘要（269家，10个指标，2006-2022）.xlsx"
        df = self.read_file(file_name=file_name)
        ent_col = self._find_enterprise_col(df)
        if ent_col is None:
            return pd.DataFrame(columns=["enterprise_name", "year", "metric_name", "value"])
        metrics = {
            "营业总收入": "revenue",
            "净利润": "net_profit",
            "资产总计": "total_assets",
            "负债合计": "total_liabilities",
        }
        rows: List[Dict[str, Any]] = []
        for _, row in df.iterrows():
            ent = self._to_standard_enterprise(str(row.get(ent_col, "")).strip())
            if not ent or ent == "nan":
                continue
            for c in df.columns:
                c_text = str(c)
                metric_key = None
                for kw, mk in metrics.items():
                    if kw in c_text:
                        metric_key = mk
                        break
                if not metric_key:
                    continue
                year = self._extract_year(c_text)
                if year is None:
                    continue
                num = self._to_number(row.get(c))
                if num is None:
                    continue
                unit = self._extract_unit(c_text)
                rows.append(
                    {
                        "enterprise_name": ent,
                        "year": year,
                        "metric_name": metric_key,
                        "value": self._unit_to_yiyuan(num, unit),
                    }
                )
        return pd.DataFrame(rows)

    def _extract_financial_ratio(self) -> pd.DataFrame:
        file_name = "26汽车A股上市公司偿债能力指标（269家，12个指标，2006-2022）.xlsx"
        df = self.read_file(file_name=file_name)
        ent_col = self._find_enterprise_col(df)
        if ent_col is None:
            return pd.DataFrame(columns=["enterprise_name", "year", "metric_name", "value"])
        rows: List[Dict[str, Any]] = []
        quick_ratio_cols = [c for c in df.columns if "速动比率" in str(c) and "保守" not in str(c)]
        quick_ratio_col_idx = {self._extract_year(str(c)): i for i, c in enumerate(df.columns) if c in quick_ratio_cols}
        if quick_ratio_cols:
            logger.info(f"速动比率列索引样本: {[(i, str(df.columns[i])) for i in sorted(quick_ratio_col_idx.values())[:3]]}")
        for _, row in df.iterrows():
            ent = self._to_standard_enterprise(str(row.get(ent_col, "")).strip())
            if not ent or ent == "nan":
                continue
            for c in df.columns:
                c_text = str(c)
                metric_key = None
                if "流动比率" in c_text:
                    metric_key = "current_ratio"
                elif c in quick_ratio_cols:
                    metric_key = "quick_ratio"
                elif "资产负债率" in c_text:
                    metric_key = "debt_asset_ratio"
                if not metric_key:
                    continue
                year = self._extract_year(c_text)
                if year is None:
                    continue
                if metric_key == "quick_ratio" and year in quick_ratio_col_idx:
                    c_idx = quick_ratio_col_idx[year]
                    num = self._to_number(row.iloc[c_idx])
                else:
                    num = self._to_number(row.get(c))
                if num is None:
                    continue
                rows.append({"enterprise_name": ent, "year": year, "metric_name": metric_key, "value": num})

        # ROE从盈利能力文件读取
        try:
            p28 = self.read_file("28汽车A股上市公司盈利能力指标（269家，6个指标，2006-2022）.xlsx")
            ent2 = self._find_enterprise_col(p28)
            if ent2 is not None:
                for _, row in p28.iterrows():
                    ent = self._to_standard_enterprise(str(row.get(ent2, "")).strip())
                    if not ent or ent == "nan":
                        continue
                    for c in p28.columns:
                        c_text = str(c)
                        if "净资产收益率" not in c_text:
                            continue
                        y = self._extract_year(c_text)
                        if y is None:
                            continue
                        n = self._to_number(row.get(c))
                        if n is None or pd.isna(n):
                            continue
                        if abs(n) > 1:
                            n = n / 100.0
                        elif "%" in c_text:
                            n = n / 100.0
                        rows.append({"enterprise_name": ent, "year": y, "metric_name": "roe", "value": n})
        except Exception:
            pass
        return pd.DataFrame(rows)

    def _extract_sales_data(self) -> pd.DataFrame:
        file_name = "2新能源汽车分厂商产销(207家厂商，201812-202210月度数据).xlsx"
        df = self.read_file(file_name=file_name)
        if df.empty:
            return pd.DataFrame(columns=["enterprise_name", "year", "metric_name", "value"])
        # 首行通常是二级表头（当期值/累计值），显式改名避免把累计值误加总
        first_row = df.iloc[0].astype(str).to_dict()
        renamed = {}
        for c in df.columns:
            sub = str(first_row.get(c, "")).strip()
            if sub and sub != "nan":
                renamed[c] = f"{c}|{sub}"
            else:
                renamed[c] = str(c)
        work = df.iloc[1:].copy().rename(columns=renamed)

        ent_col = next((c for c in work.columns if "厂商名称" in str(c) or "制造厂" in str(c) or "厂商" in str(c)), None)
        date_col = next((c for c in work.columns if "数据日期" in str(c) or "日期" in str(c)), None)
        class_col = next((c for c in work.columns if "车型大类" in str(c)), None)
        detail_col = next((c for c in work.columns if "车型细分" in str(c)), None)
        if ent_col is None or date_col is None:
            return pd.DataFrame(columns=["enterprise_name", "year", "metric_name", "value"])

        sales_cols = [c for c in work.columns if "销量" in str(c) and "当期值(辆)" in str(c)]
        prod_cols = [c for c in work.columns if "产量" in str(c) and "当期值(辆)" in str(c)]
        # file2是新能源口径，nev销量取其“销量当期值(辆)”总计行
        nev_sales_cols = list(sales_cols)

        rows: List[Dict[str, Any]] = []
        tmp = work.copy()
        tmp["__raw_ent"] = tmp[ent_col].astype(str).str.strip()
        tmp["__ent"] = tmp["__raw_ent"].map(self._to_standard_enterprise)
        tmp["__year"] = pd.to_datetime(tmp[date_col], errors="coerce").dt.year
        tmp = tmp[tmp["__year"].notna() & tmp["__ent"].ne("") & tmp["__ent"].ne("nan")]
        tmp = tmp[~tmp["__ent"].astype(str).str.contains("总计|合计", na=False)]
        if class_col is not None:
            tmp = tmp[tmp[class_col].astype(str).str.strip().eq("总计")]
        if detail_col is not None:
            tmp = tmp[tmp[detail_col].astype(str).str.strip().eq("总计")]
        # 上汽集团口径归并白名单：仅归并厂商名含“上汽”的记录
        if "__raw_ent" in tmp.columns:
            saic_mask = tmp["__ent"].astype(str).eq("上汽集团")
            if saic_mask.any():
                tmp = tmp[(~saic_mask) | (tmp["__raw_ent"].astype(str).str.contains("上汽", na=False))]

        for (ent, y), g in tmp.groupby(["__ent", "__year"]):
            year = int(y)
            # 由于缺少“1汽车分品牌产销”文件，这里总销量暂按新能源销量同口径回填，避免口径错加总
            nev_v = g[nev_sales_cols].apply(pd.to_numeric, errors="coerce").sum().sum() if nev_sales_cols else 0.0
            sales_v = nev_v
            prod_v = g[prod_cols].apply(pd.to_numeric, errors="coerce").sum().sum() if prod_cols else 0.0
            rows.extend(
                [
                    {"enterprise_name": ent, "year": year, "metric_name": "sales_volume", "value": float(sales_v)},
                    {"enterprise_name": ent, "year": year, "metric_name": "production_volume", "value": float(prod_v)},
                    {"enterprise_name": ent, "year": year, "metric_name": "nev_sales_volume", "value": float(nev_v)},
                ]
            )
        return pd.DataFrame(rows)

    def _extract_legal_data(self) -> pd.DataFrame:
        file_name = "31汽车上市公司诉讼仲裁数据(200308-202303).xlsx"
        df = self.read_file(file_name=file_name)
        code_col = next((c for c in df.columns if "公司代码" in str(c) or "证券代码" in str(c)), None)
        name_col = next((c for c in df.columns if "公司简称" in str(c) or "公司名称" in str(c)), None)
        date_col = next((c for c in df.columns if "公告日期" in str(c)), None)
        amount_col = next((c for c in df.columns if "涉案金额（元）" in str(c) or "涉案金额" in str(c)), None)
        if name_col is None or date_col is None:
            return pd.DataFrame(columns=["stock_code", "enterprise_name", "year", "lawsuit_count", "lawsuit_total_amount"])
        tmp = df.copy()
        tmp["enterprise_name"] = tmp[name_col].astype(str).str.strip()
        tmp["stock_code"] = tmp[code_col].astype(str).str.strip() if code_col is not None else ""
        tmp["year"] = pd.to_datetime(tmp[date_col], errors="coerce").dt.year
        tmp = tmp[tmp["year"].notna() & tmp["enterprise_name"].ne("") & tmp["enterprise_name"].ne("nan")]
        if amount_col is not None:
            tmp["__amt"] = pd.to_numeric(tmp[amount_col], errors="coerce").fillna(0.0)
        else:
            tmp["__amt"] = 0.0
        g = (
            tmp.groupby(["stock_code", "enterprise_name", "year"], dropna=False)
            .agg(lawsuit_count=("enterprise_name", "count"), lawsuit_total_amount=("__amt", "sum"))
            .reset_index()
        )
        g["year"] = g["year"].astype(int)
        return g

    def load_financial_metric_long(self) -> pd.DataFrame:
        abs_df = self._extract_financial_absolute()
        ratio_df = self._extract_financial_ratio()
        out = pd.concat([abs_df, ratio_df], ignore_index=True) if not abs_df.empty or not ratio_df.empty else pd.DataFrame()
        if out.empty:
            return pd.DataFrame(columns=["enterprise_name", "year", "metric_name", "value"])
        return out.drop_duplicates(subset=["enterprise_name", "year", "metric_name"], keep="last")

    def load_sales_metric_long(self) -> pd.DataFrame:
        out = self._extract_sales_data()
        if out.empty:
            return pd.DataFrame(columns=["enterprise_name", "year", "metric_name", "value"])
        return out.drop_duplicates(subset=["enterprise_name", "year", "metric_name"], keep="last")

    def build_indicator_base_frame(self, year: Optional[int] = None) -> pd.DataFrame:
        fin = self.load_financial_metric_long()
        sales = self.load_sales_metric_long()
        legal = self._extract_legal_data()
        long_df = pd.concat([fin, sales], ignore_index=True)
        if long_df.empty:
            return pd.DataFrame()
        y_series = pd.to_numeric(long_df["year"], errors="coerce")
        target_year = int(y_series.dropna().max()) if year is None else int(year)
        current = long_df[y_series.fillna(target_year).astype(int) == target_year]
        pivot = current.pivot_table(index="enterprise_name", columns="metric_name", values="value", aggfunc="last").reset_index()
        pivot.columns.name = None

        # 证券代码映射（基于企业主数据标准名）
        pivot["stock_code"] = pivot["enterprise_name"].map(
            lambda x: self.ENTERPRISE_CODE_MAP.get(self._to_standard_enterprise(str(x)), "")
        )
        pivot["report_date"] = f"{target_year}-12-31"

        # 接入司法
        if not legal.empty:
            legal_cur = legal[legal["year"] == target_year].copy()
            legal_cur["__norm"] = legal_cur["enterprise_name"].map(
                lambda x: self._norm_ent(self._to_standard_enterprise(str(x)))
            )
            pivot["__norm"] = pivot["enterprise_name"].map(
                lambda x: self._norm_ent(self._to_standard_enterprise(str(x)))
            )
            pivot = pivot.merge(
                legal_cur[["__norm", "lawsuit_count", "lawsuit_total_amount"]],
                how="left",
                on="__norm",
            )
            pivot.drop(columns=["__norm"], inplace=True)
        else:
            pivot["lawsuit_count"] = 0.0
            pivot["lawsuit_total_amount"] = 0.0

        # 兼容指标引擎字段
        rename_map = {
            "revenue": "operating_revenue",
            "debt_asset_ratio": "asset_liability_ratio",
        }
        pivot.rename(columns=rename_map, inplace=True)
        defaults = {
            "operating_revenue": 0.0,
            "net_profit": 0.0,
            "total_assets": 0.0,
            "total_liabilities": 0.0,
            "current_ratio": 0.0,
            "quick_ratio": 0.0,
            "asset_liability_ratio": 0.0,
            "sales_volume": 0.0,
            "production_volume": 0.0,
            "nev_sales_volume": 0.0,
            "lawsuit_count": 0.0,
            "lawsuit_total_amount": 0.0,
        }
        for c, v in defaults.items():
            if c not in pivot.columns:
                pivot[c] = v
            pivot[c] = pd.to_numeric(pivot[c], errors="coerce").fillna(v)

        # 万向集团口径兜底：若仅有销量口径导致财务全零，回填万向钱潮财务指标
        try:
            mask_group = pivot["enterprise_name"].astype(str).eq("万向集团")
            mask_listed = pivot["enterprise_name"].astype(str).eq("万向钱潮")
            if mask_group.any() and mask_listed.any():
                src = pivot.loc[mask_listed].iloc[0]
                for col in ["operating_revenue", "net_profit", "total_assets", "total_liabilities", "current_ratio", "quick_ratio", "roe"]:
                    group_zero = pd.to_numeric(pivot.loc[mask_group, col], errors="coerce").fillna(0.0).eq(0.0).all()
                    if group_zero:
                        pivot.loc[mask_group, col] = float(src.get(col, 0.0) or 0.0)
        except Exception:
            pass

        # 补充旧引擎必需字段
        pivot["net_assets"] = (pivot["total_assets"] - pivot["total_liabilities"]).clip(lower=0.0)
        pivot["operating_profit"] = pivot["net_profit"] / 0.85
        pivot["current_assets"] = pivot["total_assets"] * 0.45
        pivot["current_liability"] = pivot["current_assets"] / pivot["current_ratio"].replace(0, 1.2)
        pivot["inventory"] = 0.0
        pivot["accounts_receivable"] = 0.0
        pivot["short_term_loan"] = 0.0
        pivot["long_term_loan"] = 0.0
        pivot["bonds_payable"] = 0.0
        pivot["operating_cashflow"] = 0.0
        pivot["capex"] = 0.0
        pivot["rd_capitalized"] = 0.0
        pivot["rd_total"] = 0.0
        pivot["guarantee_amount"] = 0.0
        pivot["pledge_ratio"] = 0.0
        pivot["execution_amount"] = 0.0
        pivot["dishonest_count"] = 0.0
        pivot["commercial_paper_default"] = 0.0
        pivot["industry_nev_penetration"] = 35.0
        pivot["recall_count"] = 0.0
        pivot["prev_total_assets"] = pivot["total_assets"]
        pivot["prev_inventory"] = pivot["inventory"]
        pivot["prev_accounts_receivable"] = pivot["accounts_receivable"]
        pivot["prev_net_assets"] = pivot["net_assets"]
        pivot["prev_operating_revenue"] = pivot["operating_revenue"]
        return pivot

    def query_metric(self, enterprise_name: str, metric_name: str, period: Optional[str] = None) -> List[Dict[str, Any]]:
        fin = self.load_financial_metric_long()
        if fin.empty:
            return []
        out = fin[fin["enterprise_name"].astype(str).str.contains(self._norm_ent(enterprise_name), na=False)]
        if metric_name:
            out = out[out["metric_name"] == metric_name]
        if period:
            y = self._extract_year(period)
            if y:
                out = out[out["year"].fillna(y).astype(int) == y]
        return out.to_dict("records")


new_data_loader = NewDataLoader()
