"""
企业综合评分服务 - 基于31指标的ABCD评级
消费 IndicatorService 输出，提供标准化评分和排序
"""
from typing import Optional, List, Dict
from app.services.indicator_service import indicator_service


# ===== 指标权重配置 =====
DIMENSION_WEIGHTS = {
    "financial_health": 0.30,    # 财务健康度
    "industry_position": 0.25,    # 行业地位
    "legal_risk": 0.25,           # 法律风险
    "operation": 0.20,            # 运营能力
}

# 各维度指标权重
INDICATOR_WEIGHTS = {
    "financial_health": {
        "current_ratio": 0.15,
        "quick_ratio": 0.10,
        "cashflow_coverage": 0.15,
        "debt_ebitda_ratio": 0.10,
        "roe": 0.15,
        "operating_profit_margin": 0.10,
        "asset_turnover": 0.08,
        "inventory_turnover": 0.07,
        "receivables_turnover": 0.10,
    },
    "industry_position": {
        "nev_penetration": 0.30,
        "nev_gap": 0.25,
        "sales_deviation_rate": 0.20,
        "revenue_per_vehicle": 0.25,
    },
    "legal_risk": {
        "execution_ratio": 0.35,
        "dishonest_count": 0.35,
        "commercial_paper_default": 0.30,
    },
    "operation": {
        "rd_capitalization_ratio": 0.20,
        "free_cashflow": 0.25,
        "guarantee_ratio": 0.25,
        "recall_density": 0.30,
    },
}

# 指标阈值（用于计算单指标得分 0-100）
INDICATOR_THRESHOLDS = {
    # current_ratio: 流动比率，>1.5=100分，>1.0=80分，>0.8=60分，<0.8=30分
    "current_ratio": {"best": (1.5, 100), "good": (1.0, 80), "ok": (0.8, 60), "bad": (0.0, 30)},
    # quick_ratio: 速动比率，>1.0=100分，>0.8=80分，>0.5=60分，<0.5=30分
    "quick_ratio": {"best": (1.0, 100), "good": (0.8, 80), "ok": (0.5, 60), "bad": (0.0, 30)},
    # cashflow_coverage: 现金流覆盖，>0.2=100分，>0.1=80分，>0.05=60分，<0.05=30分
    "cashflow_coverage": {"best": (0.2, 100), "good": (0.1, 80), "ok": (0.05, 60), "bad": (0.0, 30)},
    # debt_ebitda_ratio: 负债/EBITDA，<2=100分，<4=80分，<6=60分，>6=30分
    "debt_ebitda_ratio": {"best": (2.0, 100), "good": (4.0, 80), "ok": (6.0, 60), "bad": (999.0, 30)},
    # roe: 净资产收益率，>15%=100分，>10%=80分，>5%=60分，<5%=30分
    "roe": {"best": (0.15, 100), "good": (0.10, 80), "ok": (0.05, 60), "bad": (-999.0, 30)},
    # operating_profit_margin: 营业利润率，>10%=100分，>5%=80分，>0%=60分，<0%=20分
    "operating_profit_margin": {"best": (0.10, 100), "good": (0.05, 80), "ok": (0.0, 60), "bad": (-999.0, 20)},
    # asset_turnover: 资产周转率，>1.0=100分，>0.7=80分，>0.4=60分，<0.4=30分
    "asset_turnover": {"best": (1.0, 100), "good": (0.7, 80), "ok": (0.4, 60), "bad": (0.0, 30)},
    # inventory_turnover: 存货周转率，>8=100分，>5=80分，>3=60分，<3=30分
    "inventory_turnover": {"best": (8.0, 100), "good": (5.0, 80), "ok": (3.0, 60), "bad": (0.0, 30)},
    # receivables_turnover: 应收账款周转率，>12=100分，>8=80分，>4=60分，<4=30分
    "receivables_turnover": {"best": (12.0, 100), "good": (8.0, 80), "ok": (4.0, 60), "bad": (0.0, 30)},
    # nev_penetration: NEV渗透率，>80%=100分，>50%=80分，>30%=60分，<30%=30分
    "nev_penetration": {"best": (0.80, 100), "good": (0.50, 80), "ok": (0.30, 60), "bad": (0.0, 30)},
    # nev_gap: NEV差距，>20=100分，>0=80分，>-10=60分，<-10=30分
    "nev_gap": {"best": (20.0, 100), "good": (0.0, 80), "ok": (-10.0, 60), "bad": (-999.0, 30)},
    # sales_deviation_rate: 产销偏差率，<0.1=100分，<0.2=80分，<0.3=60分，>0.3=30分
    "sales_deviation_rate": {"best": (0.10, 100), "good": (0.20, 80), "ok": (0.30, 60), "bad": (999.0, 30)},
    # revenue_per_vehicle: 单车营收（万元），>50=100分，>20=80分，>10=60分，<10=30分
    "revenue_per_vehicle": {"best": (50.0, 100), "good": (20.0, 80), "ok": (10.0, 60), "bad": (0.0, 30)},
    # execution_ratio: 被执行比例，0=100分，<0.01=80分，<0.05=60分，>0.05=30分
    "execution_ratio": {"best": (0.0, 100), "good": (0.01, 80), "ok": (0.05, 60), "bad": (999.0, 30)},
    # dishonest_count: 失信次数，0=100分，1=60分，>1=30分
    "dishonest_count": {"best": (0.0, 100), "good": (0.0, 80), "ok": (1.0, 60), "bad": (999.0, 30)},
    # commercial_paper_default: 商票逾期，0=100分，>0=30分
    "commercial_paper_default": {"best": (0.0, 100), "good": (0.0, 80), "ok": (0.0, 60), "bad": (999.0, 30)},
    # rd_capitalization_ratio: 研发资本化率，<0.3=100分，<0.5=80分，<0.7=60分，>0.7=30分
    "rd_capitalization_ratio": {"best": (0.3, 100), "good": (0.5, 80), "ok": (0.7, 60), "bad": (999.0, 30)},
    # free_cashflow: 自由现金流（亿元），>0=100分，<0=30分
    "free_cashflow": {"best": (1.0, 100), "good": (0.0, 80), "ok": (0.0, 60), "bad": (-999.0, 30)},
    # guarantee_ratio: 对外担保比例，<0.3=100分，<0.5=80分，<0.7=60分，>0.7=30分
    "guarantee_ratio": {"best": (0.3, 100), "good": (0.5, 80), "ok": (0.7, 60), "bad": (999.0, 30)},
    # recall_density: 召回密度（辆/万辆），<1=100分，<5=80分，<10=60分，>10=30分
    "recall_density": {"best": (1.0, 100), "good": (5.0, 80), "ok": (10.0, 60), "bad": (999.0, 30)},
}


def parse_percent(val) -> float:
    """将百分比字符串转为浮点数"""
    if val is None or val == "N/A":
        return 0.0
    if isinstance(val, str):
        val = val.replace('%', '').strip()
        try:
            return float(val) / 100
        except ValueError:
            return 0.0
    return float(val)


def parse_value(val) -> float:
    """将各种格式的值转为浮点数"""
    if val is None or val == "N/A":
        return 0.0
    if isinstance(val, str):
        # 去掉万元/元等后缀
        val = val.replace('万元', '').replace('元', '').replace(',', '').strip()
        try:
            return float(val)
        except ValueError:
            return 0.0
    return float(val)


def score_indicator(key: str, raw_val) -> float:
    """计算单个指标得分 (0-100)"""
    if raw_val is None or raw_val == "N/A":
        return 50.0  # 无数据给中间分

    threshold = INDICATOR_THRESHOLDS.get(key)
    if threshold is None:
        return 50.0

    try:
        val = float(raw_val)
    except (ValueError, TypeError):
        return 50.0

    t = threshold
    if val >= t["best"][0]:
        return t["best"][1]
    elif val >= t["good"][0]:
        # 良好到最佳之间的线性插值
        ratio = (val - t["good"][0]) / (t["best"][0] - t["good"][0])
        return t["good"][1] + ratio * (t["best"][1] - t["good"][1])
    elif val >= t["ok"][0]:
        ratio = (val - t["ok"][0]) / (t["good"][0] - t["ok"][0])
        return t["ok"][1] + ratio * (t["good"][1] - t["ok"][1])
    else:
        return t["bad"][1]


class ScoringService:
    """单例：企业综合评分服务"""

    _instance: Optional["ScoringService"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _calc_indicator_raw(self, cat_data: dict, indicator_key: str):
        """从分类数据中提取指标原始值"""
        raw = cat_data.get(indicator_key, "N/A")
        return raw

    def score_enterprise(self, stock_code: str, year: Optional[int] = None) -> Optional[Dict]:
        """对单个企业评分"""
        ent_data = indicator_service.get_enterprise_indicators(stock_code, year=year)
        if ent_data is None:
            return None

        indicators = ent_data["indicators"]
        result = {
            "stock_code": ent_data["stock_code"],
            "enterprise_name": ent_data["enterprise_name"],
            "report_date": ent_data["report_date"],
        }

        dimension_scores = {}
        indicator_scores = {}

        for dim_key, dim_weight in DIMENSION_WEIGHTS.items():
            dim_data = indicators.get(dim_key, {})
            dim_score = 0.0
            total_w = 0.0

            for ind_key, ind_weight in INDICATOR_WEIGHTS.get(dim_key, {}).items():
                raw = self._calc_indicator_raw(dim_data, ind_key)

                # 特殊处理百分比和带单位字符串
                if ind_key in ("roe", "operating_profit_margin", "nev_penetration",
                               "execution_ratio", "rd_capitalization_ratio", "guarantee_ratio"):
                    clean_val = parse_percent(raw)
                elif ind_key == "revenue_per_vehicle":
                    clean_val = parse_value(raw)
                else:
                    clean_val = parse_value(raw)

                ind_score = score_indicator(ind_key, clean_val)
                indicator_scores[f"{dim_key}.{ind_key}"] = round(ind_score, 1)

                dim_score += ind_score * ind_weight
                total_w += ind_weight

            if total_w > 0:
                dimension_scores[dim_key] = round(dim_score / total_w, 1)
            else:
                dimension_scores[dim_key] = 50.0

        # 综合得分
        total_score = sum(
            dimension_scores[d] * w
            for d, w in DIMENSION_WEIGHTS.items()
        )

        # 风险等级映射
        if total_score >= 80:
            grade = "A"
            desc = "经营优秀"
        elif total_score >= 65:
            grade = "B"
            desc = "经营良好"
        elif total_score >= 50:
            grade = "C"
            desc = "经营一般"
        else:
            grade = "D"
            desc = "经营风险"

        result["total_score"] = round(total_score, 1)
        result["grade"] = grade
        result["grade_desc"] = desc
        result["dimension_scores"] = dimension_scores
        result["indicator_scores"] = indicator_scores
        result["risk_level"] = ent_data["overall"].get("risk_level_color", "N/A")
        result["warnings"] = ent_data["overall"].get("key_warnings", [])
        result["data_quality"] = ent_data["data_quality"].get("completeness", "N/A")

        return result

    def rank_all(self, year: Optional[int] = None) -> List[Dict]:
        """对所有企业评分并排序"""
        all_data = indicator_service.get_all_indicators()
        results = []

        for ent_data in all_data:
            code = ent_data["stock_code"]
            # 补齐6位
            code_6 = str(code).zfill(6)
            score_result = self.score_enterprise(code_6, year=year)
            if score_result:
                results.append(score_result)

        # 按总分降序
        results.sort(key=lambda x: x["total_score"], reverse=True)
        for i, r in enumerate(results, 1):
            r["rank"] = i

        return results


scoring_service = ScoringService()