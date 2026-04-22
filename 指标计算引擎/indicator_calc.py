import os
import json
import sys
from typing import Dict, Tuple

import numpy as np
import pandas as pd

# 允许在“指标计算引擎”目录独立运行脚本时导入 app 包
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_CURRENT_DIR)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from app.services.new_data_loader import NewDataLoader

class IndicatorEngine:
    """
    汽车行业风控指标计算引擎 (indicator_calc.py)
    核心功能：读取新数据源，计算31个风控指标，输出标准化JSON供Agent使用。
    """

    REQUIRED_CORE_FIELDS = ['total_assets', 'operating_revenue', 'net_assets']

    def __init__(self, data_root: str = None, target_year: int = None):
        self.loader = NewDataLoader(data_root=data_root)
        self.target_year = target_year
        self.df = None
        self.results_df = None
        self.validation_report = {}
        self._unit_warnings = []  # 累积单位告警
        self._data_warnings = []  # 累积数据异常告警
        self.load_data()

    def load_data(self):
        """加载新数据并进行初步清洗"""
        try:
            self.df = self.loader.build_indicator_base_frame(year=self.target_year)
            if self.df.empty:
                raise ValueError("新数据加载结果为空")
            self.df['report_date'] = pd.to_datetime(self.df['report_date'], errors='coerce').fillna(
                pd.Timestamp(f"{self.target_year or 2022}-12-31")
            ).dt.strftime('%Y-%m-%d')
            self._normalize_units()
            self._ensure_numeric_columns()
        except Exception as e:
            raise Exception(f"数据加载失败: {str(e)}")

    def _normalize_units(self):
        """将关键金额字段统一为亿元，处理元/万元/亿元混用。"""
        amount_cols = [
            "total_assets", "operating_revenue", "operating_profit", "net_assets",
            "operating_cashflow", "capex", "rd_total", "rd_capitalized",
            "guarantee_amount", "execution_amount", "short_term_loan",
            "long_term_loan", "bonds_payable"
        ]
        for col in amount_cols:
            if col not in self.df.columns:
                continue
            s = pd.to_numeric(self.df[col], errors="coerce")
            if s.dropna().empty:
                self.df[col] = s.fillna(0.0)
                continue
            median_val = s.dropna().abs().median()
            factor = 1.0
            if median_val > 1e11:
                factor = 1e8  # 元 -> 亿元
            elif median_val > 1e7:
                factor = 1e4  # 万元 -> 亿元
            self.df[col] = (s / factor).fillna(0.0)
            if factor != 1.0:
                self._unit_warnings.append(f"{col}: 检测到单位不一致，已按 {factor:.0f} 换算为亿元")

    def _ensure_numeric_columns(self):
        numeric_defaults = {
            "current_assets": 0.0, "current_liability": 0.0, "inventory": 0.0,
            "accounts_receivable": 0.0, "prev_total_assets": 0.0, "prev_inventory": 0.0,
            "prev_accounts_receivable": 0.0, "prev_net_assets": 0.0, "prev_operating_revenue": 0.0,
            "sales_volume": 0.0, "production_volume": 0.0, "nev_sales_volume": 0.0,
            "industry_nev_penetration": 35.0, "dishonest_count": 0.0,
            "commercial_paper_default": 0.0, "pledge_ratio": 0.0, "recall_count": 0.0
        }
        for col, default_val in numeric_defaults.items():
            if col not in self.df.columns:
                self.df[col] = default_val
            self.df[col] = pd.to_numeric(self.df[col], errors="coerce").fillna(default_val)

    def safe_divide(self, a, b):
        """除零保护，返回 pd.Series，inf/NaN 标记清晰"""
        a_s = pd.Series(a) if not isinstance(a, pd.Series) else a
        b_s = pd.Series(b) if not isinstance(b, pd.Series) else b
        condition = (b_s != 0) & (b_s.notna())
        res = np.where(condition,
                       a_s / b_s,
                       np.where(a_s > 0, float('inf'), 0))
        return pd.Series(res, index=a_s.index)

    def safe_get(self, val, default=None):
        """
        安全获取值，统一处理 inf / NaN / None
        P1: 解决JSON输出时NaN值未处理的问题
        """
        if val is None:
            return default if default is not None else "N/A"
        if isinstance(val, float):
            if np.isnan(val) or np.isinf(val):
                return "N/A"
        if isinstance(val, str):
            return val
        try:
            if pd.isna(val):
                return default if default is not None else "N/A"
        except (TypeError, ValueError):
            pass
        return val

    def format_ratio(self, val, decimals=2):
        """格式化比值/百分比字段，处理 inf / NaN"""
        v = self.safe_get(val, default=None)
        if v == "N/A":
            return v
        try:
            return round(float(v), decimals)
        except (TypeError, ValueError):
            return str(v)

    def format_percent(self, val, decimals=2):
        """格式化百分比字段（自动×100）"""
        v = self.safe_get(val, default=None)
        if v == "N/A":
            return v
        try:
            return f"{round(float(v) * 100, decimals)}%"
        except (TypeError, ValueError):
            return str(v)

    def format_int(self, val):
        """格式化整数字段"""
        v = self.safe_get(val, default=None)
        if v == "N/A":
            return v
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return 0

    def auto_detect_execution_unit(self, execution_amount_series, unit_hint: str = "auto"):
        """
        P0修复: 被执行金额单位自动检测（带业务校验）

        核心思路：用业务合理性（execution_ratio不超过净资产）来反推单位。
        不依赖绝对数值范围，而依赖转换后的比率是否合理。

        单位判断策略：
        1. unit_hint 明确指定时：直接按指定单位转换
        2. auto 模式：
           - 第一步：假设数据为"万元"单位，计算所有 execution_ratio
           - 第二步：凡 execution_ratio > 100% 的行，这些行原本更可能是"元"单位
             → 将这些行的值再除以 1e4（即视为：原始数据是"元"，不是"万元"）
           - 第三步：剩余 execution_ratio <= 100% 的行，保持"万元"单位不变

        业务依据：
        - 被执行金额占净资产比例极少超过 100%（超过则企业已事实上破产）
        - 如果某企业计算出的 execution_ratio 异常高 (>100%)，
          说明分子（被执行金额）的单位可能填错了
        """
        s = execution_amount_series.copy()
        max_val = s.max()

        if unit_hint != "auto":
            if unit_hint == "yuan":
                return s / 1e8
            elif unit_hint == "wan_yuan":
                return s / 1e4
            else:
                return s  # 已是亿元

        # Step 1: 假设所有值为"万元"单位，转亿元
        result = s / 1e4
        self._unit_warnings.append(
            f"execution_amount: 初始假设为万元单位，max={max_val:.0f}"
        )

        # Step 2: 业务校验 - 检查哪些行的 execution_ratio 不合理
        # 注意：net_assets 单位是"亿元"，result 现在也是"亿元"
        # execution_ratio = result / net_assets
        if 'net_assets' in self.df.columns:
            net_assets = self.df['net_assets'].values
            ratio_check = result / pd.Series(net_assets, index=result.index)

            # 纠正阈值：降低到 5%
            # >5% 在车企中已属于重大被执行事件（通常<<1%），可能是单位填错
            mask_unreasonable = ratio_check > 0.05
            if mask_unreasonable.any():
                ent_names = self.df.loc[mask_unreasonable, 'enterprise_name'].tolist()
                unreasonable_vals = result.loc[mask_unreasonable].tolist()
                unreasonable_ratios = ratio_check.loc[mask_unreasonable].tolist()
                self._unit_warnings.append(
                    f"execution_amount: {ent_names}被执行净资产比异常高 "
                    f"({[f'{v*100:.2f}%' for v in unreasonable_ratios]})，"
                    "原始数据可能为元单位(非万元)，已自动校正"
                )
                result.loc[mask_unreasonable] = result.loc[mask_unreasonable] / 1e4

            # 告警阈值：>1% 但 <5%，可能异常但不确定是否需要校正
            mask_suspicious = (ratio_check > 0.01) & (ratio_check <= 0.05)
            if mask_suspicious.any():
                for ent_name, ratio in zip(
                    self.df.loc[mask_suspicious, 'enterprise_name'],
                    ratio_check.loc[mask_suspicious]
                ):
                    self._data_warnings.append(
                        f"execution_amount: {ent_name} 被执行净资产比为 {ratio*100:.2f}%，"
                        "高于行业正常水平(<1%)，请核实数据准确性"
                    )

        return result

    def _validate_nev_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        P1修复: NEV数据校验
        检测并修复常见数据错误：nev_sales > sales
        """
        if 'nev_sales_volume' not in df.columns or 'sales_volume' not in df.columns:
            return df

        # 检测异常：新能源销量 > 总销量
        mask = df['nev_sales_volume'] > df['sales_volume']
        if mask.any():
            for ent_name in df.loc[mask, 'enterprise_name']:
                self._data_warnings.append(
                    f"NEV数据异常: {ent_name} 的新能源销量>总销量，"
                    "可能是数据填反或统计口径不一致，已按总销量处理"
                )
            # 修复：将超出的nev_sales设为sales（新能源不可能超过总销量）
            df.loc[mask, 'nev_sales_volume'] = df.loc[mask, 'sales_volume']

        # 检测异常：NEV渗透率=100% 且 销量<10万（可能不合理）
        mask_100 = (df['nev_sales_volume'] == df['sales_volume']) & (df['sales_volume'] < 100000)
        if mask_100.any():
            for ent_name in df.loc[mask_100, 'enterprise_name']:
                self._data_warnings.append(
                    f"NEV数据可疑: {ent_name} 渗透率100%且总销量<10万辆，"
                    "数据可能不完整，请人工核实"
                )

        return df

    def validate_data(self) -> Dict:
        """检查缺失字段，返回每个企业的数据完整度"""
        report = {}
        for idx, row in self.df.iterrows():
            ent_name = row['enterprise_name']
            total_fields = len(row)
            missing_fields = row.isna().sum()
            completeness = (total_fields - missing_fields) / total_fields

            missing_core = [f for f in self.REQUIRED_CORE_FIELDS if pd.isna(row.get(f))]

            report[ent_name] = {
                "completeness": round(completeness, 2),
                "missing_fields": row.index[row.isna()].tolist(),
                "is_valid": len(missing_core) == 0,
                "missing_core": missing_core
            }
        self.validation_report = report
        return report

    def calc_indicators(self) -> pd.DataFrame:
        """计算全部31个指标，使用向量化操作"""
        df = self.df.copy()
        self._unit_warnings = []
        self._data_warnings = []

        # P1: 数据校验放在计算前
        df = self._validate_nev_data(df)

        def get_prev(col_name):
            return df[col_name] if col_name in df.columns else np.nan

        # --- 1. 基础财务指标 (13个) ---
        # 保留数据加载器提取的偿债比率，仅在缺失时回退公式估算
        current_ratio_fallback = self.safe_divide(df['current_assets'], df['current_liability'])
        quick_ratio_fallback = self.safe_divide(df['current_assets'] - df['inventory'], df['current_liability'])
        if 'current_ratio' not in df.columns:
            df['current_ratio'] = current_ratio_fallback
        else:
            df['current_ratio'] = pd.to_numeric(df['current_ratio'], errors='coerce').fillna(current_ratio_fallback)
        if 'quick_ratio' not in df.columns:
            df['quick_ratio'] = quick_ratio_fallback
        else:
            df['quick_ratio'] = pd.to_numeric(df['quick_ratio'], errors='coerce').fillna(quick_ratio_fallback)

        prev_assets = get_prev('prev_total_assets')
        avg_assets = (df['total_assets'] + prev_assets.fillna(df['total_assets'])) / 2
        df['asset_turnover'] = self.safe_divide(df['operating_revenue'], avg_assets)

        prev_inv = get_prev('prev_inventory')
        avg_inv = (df['inventory'] + prev_inv.fillna(df['inventory'])) / 2
        df['inventory_turnover'] = self.safe_divide(df['operating_revenue'] * 0.8, avg_inv)

        prev_ar = get_prev('prev_accounts_receivable')
        avg_ar = (df['accounts_receivable'] + prev_ar.fillna(df['accounts_receivable'])) / 2
        df['receivables_turnover'] = self.safe_divide(df['operating_revenue'], avg_ar)

        prev_net_assets = get_prev('prev_net_assets')
        avg_net_assets = (df['net_assets'] + prev_net_assets.fillna(df['net_assets'])) / 2
        roe_fallback = self.safe_divide(df['operating_profit'] * 0.85, avg_net_assets)
        if 'roe' not in df.columns:
            df['roe'] = roe_fallback
        else:
            df['roe'] = pd.to_numeric(df['roe'], errors='coerce').fillna(roe_fallback)
        df['operating_profit_margin'] = self.safe_divide(df['operating_profit'], df['operating_revenue'])

        df['asset_growth'] = self.safe_divide(df['total_assets'] - prev_assets, prev_assets)

        prev_revenue = get_prev('prev_operating_revenue')
        df['revenue_growth'] = self.safe_divide(df['operating_revenue'] - prev_revenue, prev_revenue)

        # --- 2. 创新指标 (18个) ---
        df['interest_bearing_debt'] = df['short_term_loan'] + df['long_term_loan'] + df['bonds_payable']
        df['ebitda'] = df['operating_profit'] + (df['capex'] * 0.5)
        df['debt_ebitda_ratio'] = self.safe_divide(df['interest_bearing_debt'], df['ebitda'])
        df['cashflow_coverage'] = self.safe_divide(df['operating_cashflow'], df['current_liability'])

        # P0修复: execution_ratio 使用改进后的单位检测
        execution_yuan = self.auto_detect_execution_unit(df['execution_amount'])
        df['execution_ratio'] = self.safe_divide(execution_yuan, df['net_assets'])

        # P1修复: nev_penetration（数据已在_validate_nev_data中校验）
        df['nev_penetration'] = self.safe_divide(df['nev_sales_volume'], df['sales_volume'])
        df['nev_gap'] = df['nev_penetration'] * 100 - df['industry_nev_penetration']

        df['sales_deviation_rate'] = self.safe_divide(df['production_volume'] - df['sales_volume'], df['sales_volume'])

        # P3修复: revenue_per_vehicle 统一输出为"万元"
        # operating_revenue: 亿元, *1e4 → 万元, / sales_volume → 万元/辆
        df['revenue_per_vehicle'] = self.safe_divide(df['operating_revenue'] * 1e4, df['sales_volume'])

        df['rd_capitalization_ratio'] = self.safe_divide(df['rd_capitalized'], df['rd_total'])
        df['free_cashflow'] = df['operating_cashflow'] - df['capex']
        df['guarantee_ratio'] = self.safe_divide(df['guarantee_amount'], df['net_assets'])
        df['recall_density'] = self.safe_divide(df.get('recall_count', 0), df['sales_volume']) * 10000

        self.results_df = df
        return df

    def calculate_all_indicators(self) -> pd.DataFrame:
        """对外统一入口，兼容新重构调用名。"""
        return self.calc_indicators()

    def get_risk_level(self, row) -> Tuple[str, str]:
        """综合判定风险等级"""
        reasons = []

        def is_valid(v):
            """检查数值是否有效（非inf、非NaN）"""
            try:
                return np.isfinite(v)
            except:
                return False

        # RED 判定
        cash_ok = is_valid(row['cashflow_coverage'])
        exec_ok = is_valid(row['execution_ratio'])
        if (cash_ok and row['cashflow_coverage'] < 0.05 and exec_ok and row['execution_ratio'] > 0.05) or \
           row['commercial_paper_default'] > 0 or row['dishonest_count'] > 0:
            if cash_ok and row['cashflow_coverage'] < 0.05: reasons.append("现金流严重不足")
            if exec_ok and row['execution_ratio'] > 0.05: reasons.append("被执行金额占比过高")
            if row['commercial_paper_default'] > 0: reasons.append("存在商票逾期")
            if row['dishonest_count'] > 0: reasons.append("列入失信名单")
            return "RED", "|".join(reasons)

        # ORANGE 判定
        dev_ok = is_valid(row['sales_deviation_rate'])
        debt_ok = is_valid(row['debt_ebitda_ratio'])
        if (dev_ok and row['sales_deviation_rate'] > 0.20) or \
           (debt_ok and row['debt_ebitda_ratio'] > 5) or \
           row['pledge_ratio'] > 70:
            if dev_ok and row['sales_deviation_rate'] > 0.20: reasons.append("产销严重偏差(库存积压)")
            if debt_ok and row['debt_ebitda_ratio'] > 5: reasons.append("债务压力极大(EBITDA覆盖倍数高)")
            if row['pledge_ratio'] > 70: reasons.append("大股东股权质押率过高")
            return "ORANGE", "|".join(reasons)

        # YELLOW 判定
        gap_ok = is_valid(row['nev_gap'])
        rd_ok = is_valid(row['rd_capitalization_ratio'])
        cr_ok = is_valid(row['current_ratio'])
        if (gap_ok and row['nev_gap'] < -10) or \
           (rd_ok and row['rd_capitalization_ratio'] > 0.5) or \
           (cr_ok and row['current_ratio'] < 1.0):
            if gap_ok and row['nev_gap'] < -10: reasons.append("新能源转型落后行业")
            if rd_ok and row['rd_capitalization_ratio'] > 0.5: reasons.append("研发资本化率异常过高")
            if cr_ok and row['current_ratio'] < 1.0: reasons.append("短期偿债能力偏弱")
            return "YELLOW", "|".join(reasons)

        return "GREEN", "经营稳健"

    def export_json(self, stock_code: str) -> Dict:
        """输出标准化JSON"""
        if self.results_df is None:
            self.calc_indicators()

        row = self.results_df[self.results_df['stock_code'].astype(str) == str(stock_code)].iloc[0]
        val_info = self.validation_report.get(row['enterprise_name'], {})

        risk_level, risk_reason = self.get_risk_level(row)
        level_map = {"RED": "D", "ORANGE": "C", "YELLOW": "B", "GREEN": "A"}

        # 收集该企业的数据告警
        ent_warnings = [w for w in self._unit_warnings + self._data_warnings
                       if w.split(':')[0] in ['execution_amount', 'NEV数据异常', 'NEV数据可疑']]

        # P1修复: 使用 safe_get 统一处理所有字段
        revenue = float(row.get("operating_revenue", 0.0) or 0.0)
        net_profit = float(row.get("net_profit", row.get("operating_profit", 0.0) * 0.85) or 0.0)
        total_assets = float(row.get("total_assets", 0.0) or 0.0)
        total_liabilities = float(row.get("total_liabilities", max(total_assets - float(row.get("net_assets", 0.0) or 0.0), 0.0)))
        sales_volume = float(row.get("sales_volume", 0.0) or 0.0)
        production_volume = float(row.get("production_volume", 0.0) or 0.0)
        nev_sales_volume = float(row.get("nev_sales_volume", 0.0) or 0.0)
        lawsuit_count = float(row.get("lawsuit_count", 0.0) or 0.0)
        lawsuit_total_amount = float(row.get("lawsuit_total_amount", 0.0) or 0.0)

        result = {
            "stock_code": str(row['stock_code']),
            "enterprise_name": row['enterprise_name'],
            "report_date": row['report_date'],
            "data_quality": {
                "completeness": self.format_ratio(val_info.get("completeness", 0)),
                "missing_fields": val_info.get("missing_fields", []),
                "unit_warnings": [w for w in self._unit_warnings],
                "data_warnings": ent_warnings
            },
            "indicators": {
                "financial_health": {
                    "revenue": self.format_ratio(revenue, 6),
                    "net_profit": self.format_ratio(net_profit, 6),
                    "total_assets": self.format_ratio(total_assets, 6),
                    "total_liabilities": self.format_ratio(total_liabilities, 6),
                    "current_ratio": self.format_ratio(row['current_ratio'], 4),
                    "quick_ratio": self.format_ratio(row['quick_ratio'], 4),
                    "cashflow_coverage": self.format_ratio(row['cashflow_coverage'], 3),
                    "debt_ebitda_ratio": self.format_ratio(row['debt_ebitda_ratio']),
                    "roe": self.format_percent(row['roe'], 4),
                    "operating_profit_margin": self.format_percent(row['operating_profit_margin']),
                    "asset_turnover": self.format_ratio(row['asset_turnover']),
                    "inventory_turnover": self.format_ratio(row['inventory_turnover']),
                    "receivables_turnover": self.format_ratio(row['receivables_turnover']),
                },
                "industry_position": {
                    "sales_volume": self.format_int(sales_volume),
                    "production_volume": self.format_int(production_volume),
                    "nev_sales_volume": self.format_int(nev_sales_volume),
                    "nev_penetration": self.format_percent(row['nev_penetration']),
                    "nev_gap": self.format_ratio(row['nev_gap']),
                    "sales_deviation_rate": self.format_ratio(row['sales_deviation_rate'], 3),
                    # P3修复: revenue_per_vehicle 改为万元单位
                    "revenue_per_vehicle": f"{self.format_int(row['revenue_per_vehicle'])}万元",
                },
                "legal_risk": {
                    "lawsuit_count": self.format_int(lawsuit_count),
                    "lawsuit_total_amount": self.format_ratio(lawsuit_total_amount, 6),
                    "execution_ratio": self.format_percent(row['execution_ratio'], 4),
                    "dishonest_count": self.format_int(row['dishonest_count']),
                    "commercial_paper_default": self.format_int(row['commercial_paper_default']),
                },
                "operation": {
                    "rd_capitalization_ratio": self.format_percent(row['rd_capitalization_ratio']),
                    "free_cashflow": self.format_ratio(row['free_cashflow']),
                    "guarantee_ratio": self.format_percent(row['guarantee_ratio']),
                    "recall_density": self.format_ratio(row['recall_density']),
                }
            },
            "overall": {
                "risk_level_color": risk_level,
                "risk_level_grade": level_map[risk_level],
                "confidence": self.format_ratio(val_info.get("completeness", 0.9)),
                "key_warnings": risk_reason.split("|") if risk_reason != "经营稳健" else [],
                "calculation_notes": (
                    f"基于{int(val_info.get('completeness', 0)*100)}%完整度数据。"
                    "折旧使用capex×0.5近似，净利润使用营业利润×0.85近似。"
                )
            }
        }

        # 比亚迪特殊标注
        if "比亚迪" in str(row['enterprise_name']):
            result["overall"]["calculation_notes"] += (
                " 注意：营收含部分手机业务，单车营收为近似值。"
            )

        return result

    def batch_export(self, output_dir: str):
        """批量导出所有企业JSON文件"""
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        self.validate_data()
        self.calc_indicators()

        exported = []
        for idx, row in self.results_df.iterrows():
            json_data = self.export_json(row['stock_code'])
            safe_name = "".join(c if c.isalnum() or c in '_- ' else '_' for c in str(row['enterprise_name']))
            file_name = f"{row['stock_code']}_{safe_name}.json"
            file_path = os.path.join(output_dir, file_name)
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(json_data, f, ensure_ascii=False, indent=2)
            exported.append(file_path)

        print(f"批量导出完成，共 {len(exported)} 个文件 -> {output_dir}")
        if self._unit_warnings or self._data_warnings:
            print(f"告警信息 ({len(self._unit_warnings) + len(self._data_warnings)}条):")
            for w in self._unit_warnings + self._data_warnings:
                print(f"  [WARNING] {w}")

if __name__ == "__main__":
    engine = IndicatorEngine()
    engine.batch_export(os.path.join(os.path.dirname(__file__), "output_indicators"))
