"""
指标种子数据初始化脚本
将31个核心风控指标的定义写入 indicator_definition 表
"""

from datetime import datetime
from app.db.session import SessionLocal
from app.db.indicator_models import IndicatorCategory, IndicatorDefinition


def seed_indicator_definitions():
    """初始化指标定义数据"""
    db = SessionLocal()

    try:
        # 检查是否已有数据
        existing = db.query(IndicatorCategory).count()
        if existing > 0:
            print(f"指标分类已存在 ({existing} 条)，跳过初始化")
            return

        # ==================== 指标分类 ====================
        categories = [
            ("financial_health", "财务健康", "偿债能力、盈利能力、运营效率等财务指标", 1),
            ("industry_position", "行业地位", "新能源渗透率、产销偏差、市场份额等", 2),
            ("legal_risk", "法律风险", "被执行、失信、商票逾期、质押等", 3),
            ("operation", "运营能力", "研发资本化、自由现金流、担保、召回等", 4),
        ]

        cat_map = {}
        for code, name, desc, order in categories:
            cat = IndicatorCategory(
                category_code=code,
                category_name=name,
                description=desc,
                sort_order=order
            )
            db.add(cat)
        db.flush()
        for code, name, desc, order in categories:
            cat_map[code] = db.query(IndicatorCategory).filter_by(category_code=code).first().id

        # ==================== 指标定义 ====================
        indicators = [
            # --- 财务健康 (13个) ---
            ("current_ratio", "流动比率", "流动资产/流动负债，反映短期偿债能力", "financial_health", "核心", "低", "财报", "Q", "倍", "流动资产/流动负债",
             ["current_assets", "current_liability"], None, "分母=0→N/A", 0.5, 0.8, 1.0, 0),
            ("quick_ratio", "速动比率", "(流动资产-存货)/流动负债，去除库存影响", "financial_health", "核心", "低", "财报", "Q", "倍", "(流动资产-存货)/流动负债",
             ["current_assets", "inventory", "current_liability"], None, "分母=0→N/A", 0.3, 0.5, 0.8, 1),
            ("cashflow_coverage", "现金覆盖率", "经营现金流/流动负债，核心预警指标", "financial_health", "核心", "高", "财报", "Q", "倍", "经营现金流/流动负债",
             ["operating_cashflow", "current_liability"], None, "分母=0→N/A", 0.05, 0.1, 0.2, 2),
            ("debt_ebitda_ratio", "有息负债/EBITDA", "衡量长期偿债能力，EBITDA=营业利润+折旧(≈capex×0.5)", "financial_health", "核心", "中", "财报", "Q", "倍", "(短贷+长贷+债券)/EBITDA",
             ["short_term_loan", "long_term_loan", "bonds_payable", "capex", "operating_profit"], None, "分母=0→N/A", 5, 3, 2, 3),
            ("roe", "净资产收益率", "净利润/平均净资产，反映股东回报", "financial_health", "核心", "低", "财报", "Q", "%", "营业利润×0.85/平均净资产",
             ["operating_profit", "net_assets", "prev_net_assets"], None, "分母=0→N/A", None, None, None, 4),
            ("operating_profit_margin", "营业利润率", "营业利润/营业收入，反映盈利质量", "financial_health", "核心", "低", "财报", "Q", "%", "营业利润/营业收入",
             ["operating_profit", "operating_revenue"], None, "分母=0→N/A", None, None, None, 5),
            ("asset_turnover", "总资产周转率", "营业收入/平均总资产，反映资产使用效率", "financial_health", "重要", "低", "财报", "Q", "次", "营收/平均总资产",
             ["operating_revenue", "total_assets", "prev_total_assets"], None, "分母=0→N/A", None, None, None, 6),
            ("inventory_turnover", "存货周转率", "营业成本×0.8/平均存货，反映存货管理效率", "financial_health", "核心", "低", "财报", "Q", "次", "成本/平均存货",
             ["operating_revenue", "inventory", "prev_inventory"], None, "分母=0→N/A", None, None, None, 7),
            ("receivables_turnover", "应收账款周转率", "营业收入/平均应收账款，反映回款速度", "financial_health", "核心", "低", "财报", "Q", "次", "营收/平均应收账款",
             ["operating_revenue", "accounts_receivable", "prev_accounts_receivable"], None, "分母=0→N/A", None, None, None, 8),
            ("asset_growth", "总资产增长率", "(本期-上期)/上期，反映扩张速度", "financial_health", "重要", "低", "财报", "Q", "%", "(本期-上期)/上期",
             ["total_assets", "prev_total_assets"], None, "上期=0→N/A", None, None, None, 9),
            ("revenue_growth", "营业收入增长率", "(本期-上期)/上期，反映成长性", "financial_health", "重要", "低", "财报", "Q", "%", "(本期-上期)/上期",
             ["operating_revenue", "prev_operating_revenue"], None, "上期=0→N/A", None, None, None, 10),
            ("roa", "总资产报酬率", "EBIT/平均总资产，反映整体盈利能力", "financial_health", "重要", "低", "财报", "Q", "%", "EBIT/平均总资产",
             ["operating_profit", "capex", "total_assets", "prev_total_assets"], None, "分母=0→N/A", None, None, None, 11),
            ("interest_bearing_debt", "有息负债总额", "短贷+长贷+债券，反映带息债务规模", "financial_health", "重要", "低", "财报", "Q", "亿元", "短贷+长贷+债券",
             ["short_term_loan", "long_term_loan", "bonds_payable"], 0, "无数据=0", None, None, None, 12),

            # --- 行业地位 (6个) ---
            ("nev_penetration", "新能源渗透率", "企业新能源销量/总销量，反映转型程度", "industry_position", "核心", "中", "乘联会", "M", "%", "新能源销量/总销量",
             ["nev_sales_volume", "sales_volume"], 0, "无数据=0", None, None, None, 13),
            ("nev_gap", "新能源渗透率缺口", "企业渗透率-行业渗透率，>0为领先，<0为落后", "industry_position", "重要", "中", "中汽协", "M", "%", "企业-行业渗透率",
             ["nev_penetration", "industry_nev_penetration"], 0, "无数据=0", -10, -5, 0, 14),
            ("sales_deviation_rate", "产销偏差率", "(产量-销量)/销量，>0为库存积压，<-10%为供不应求", "industry_position", "核心", "中", "乘联会", "M", "%", "(产量-销量)/销量",
             ["production_volume", "sales_volume"], 0, "销量=0→N/A", 0.20, 0.10, 0.05, 15),
            ("revenue_per_vehicle", "单车营收", "营业收入/销量，反映产品定价能力", "industry_position", "核心", "-", "财报+乘联会", "Q", "万元", "营收(亿元)×10000/销量(辆)",
             ["operating_revenue", "sales_volume"], 0, "销量=0→N/A", None, None, None, 16),
            ("market_concentration", "市值集中度", "市值/行业总市值，反映市场份额", "industry_position", "重要", "低", "东财API", "Q", "%", "市值/行业总市值",
             [], 0, "无数据=0", None, None, None, 17),
            ("capacity_util", "产能利用率", "产量/设计产能，反映产能闲置风险", "industry_position", "重要", "低", "工信部", "半年", "%", "产量/设计产能",
             [], None, "缺失=上期", None, None, None, 18),

            # --- 法律风险 (5个) ---
            ("execution_ratio", "被执行金额/净资产", "被执行金额/净资产，>5%为严重风险", "legal_risk", "核心", "高", "执行信息网", "T", "%", "被执行金额(亿元)/净资产(亿元)",
             ["execution_amount", "net_assets"], 0, "无数据=0，反爬失败=0", 0.05, 0.01, 0.005, 19),
            ("dishonest_count", "失信被执行次数", "列入失信被执行人名单次数", "legal_risk", "核心", "高", "执行网", "T", "次", "无依赖",
             [], 0, "无数据=0", 1, 0, 0, 20),
            ("commercial_paper_default", "商票逾期次数", "商业承兑汇票逾期次数", "legal_risk", "核心", "高", "票交所PDF", "M", "次", "无依赖",
             [], 0, "未发布=0", 1, 0, 0, 21),
            ("pledge_ratio", "大股东质押比例", "大股东累计质押比例，>70%为高风险", "legal_risk", "重要", "低", "财报", "Q", "%", "无依赖",
             [], 0, "无质押=0", 70, 50, 30, 22),
            ("dispute_count", "借贷纠纷数", "裁判文书网借贷纠纷数量", "legal_risk", "重要", "高", "裁判文书", "T", "次", "无依赖",
             [], 0, "缺失=0", None, None, None, 23),

            # --- 运营能力 (7个) ---
            ("rd_capitalization_ratio", "研发资本化率", "资本化研发/研发总额，>50%为异常", "operation", "重要", "低", "财报附注", "Q", "%", "资本化研发/研发总额",
             ["rd_capitalized", "rd_total"], 0, "无数据=0", 0.5, 0.3, 0.2, 24),
            ("free_cashflow", "自由现金流", "经营现金流-资本支出，反映资金剩余", "operation", "核心", "低", "财报", "Q", "亿元", "经营现金流-capex",
             ["operating_cashflow", "capex"], 0, "缺失=0", None, None, None, 25),
            ("guarantee_ratio", "对外担保/净资产", "担保金额/净资产，>50%为高风险", "operation", "重要", "低", "财报附注", "Q", "%", "担保/净资产",
             ["guarantee_amount", "net_assets"], 0, "无担保=0", 0.5, 0.3, 0.2, 26),
            ("recall_density", "召回密度", "召回数/销量(万)，反映质量风险", "operation", "重要", "中", "市监总局", "T", "辆/万辆", "召回数/销量×10000",
             ["recall_count", "sales_volume"], 0, "缺失=0", None, None, None, 27),
            ("complaint_rank", "投诉排名", "车质网投诉排名", "operation", "重要", "中", "车质网", "M", "名", "无依赖",
             [], 999, "缺失=999", None, None, None, 28),
            ("deducted_margin", "扣非净利润率", "扣非净利润/营收，反映主营业务盈利", "operation", "核心", "低", "财报", "Q", "%", "扣非净利/营收",
             ["operating_profit", "operating_revenue"], 0, "分母=0→N/A", None, None, None, 29),
            ("sentiment_score", "负面情感得分", "舆情NLP负面情感指数，>0.7为高负面", "operation", "可选", "中", "NLP API", "日", "分", "无依赖",
             [], 0, "缺失=0", 0.7, 0.5, 0.3, 30),
        ]

        for (code, name, desc, cat_code, importance, risk, source, freq, unit,
             formula, input_fields, default_val, missing, th_red, th_orange, th_yellow, sort) in indicators:
            ind = IndicatorDefinition(
                indicator_code=code,
                indicator_name=name,
                description=desc,
                category_id=cat_map[cat_code],
                importance_level=importance,
                risk_level=risk,
                data_source=source,
                frequency=freq,
                unit=unit,
                formula=formula,
                input_fields=input_fields,
                default_value=default_val,
                missing_handling=missing,
                threshold_red=th_red,
                threshold_orange=th_orange,
                threshold_yellow=th_yellow,
                sort_order=sort
            )
            db.add(ind)

        db.commit()
        print(f"✅ 指标定义初始化完成：{len(indicators)} 个指标，{len(categories)} 个分类")

        # 打印汇总
        for cat_code, cat_name, _, _ in categories:
            cat_id = cat_map[cat_code]
            count = db.query(IndicatorDefinition).filter_by(category_id=cat_id).count()
            print(f"  - {cat_name}（{cat_code}）: {count} 个指标")

    except Exception as e:
        db.rollback()
        print(f"❌ 初始化失败: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    print("=" * 50)
    print("初始化指标定义...")
    seed_indicator_definitions()