import plotly.graph_objects as go
import plotly.express as px
from plotly.io import to_json
from typing import List, Dict
import pandas as pd


def generate_financial_trend_chart(data: List[Dict], indicators: List[str]) -> str:
    """生成财务趋势图表（JSON格式，供前端渲染）"""
    df = pd.DataFrame(data)
    fig = go.Figure()

    for indicator in indicators:
        if indicator in df.columns:
            fig.add_trace(
                go.Line(
                    x=df["report_year"],
                    y=df[indicator],
                    name=indicator
                )
            )

    fig.update_layout(
        title="财务指标趋势",
        xaxis_title="年份",
        yaxis_title="指标值",
        template="plotly_white"
    )

    return to_json(fig)


def generate_industry_comparison_chart(enterprise_data: Dict, industry_avg: Dict) -> str:
    """生成企业与行业均值对比图表"""
    indicators = ["gross_margin", "net_profit_margin", "roe", "asset_liability_ratio"]
    enterprise_values = [enterprise_data.get(ind, 0) for ind in indicators]
    industry_values = [industry_avg.get(ind, 0) for ind in indicators]

    fig = go.Figure(data=[
        go.Bar(name="企业值", x=indicators, y=enterprise_values),
        go.Bar(name="行业均值", x=indicators, y=industry_values)
    ])

    fig.update_layout(
        title="企业VS行业均值对比",
        barmode="group",
        template="plotly_white"
    )

    return to_json(fig)


def generate_risk_heatmap(risk_data: List[Dict]) -> str:
    """生成风险热力图"""
    risk_types = [item["risk_type"] for item in risk_data]
    risk_levels = [item["risk_level"] for item in risk_data]

    # 风险等级映射为数值
    level_map = {"低": 1, "中": 2, "高": 3, "极高": 4}
    risk_scores = [level_map.get(level, 1) for level in risk_levels]

    fig = px.imshow(
        [risk_scores],
        labels=dict(x="风险类型", y="风险等级", color="风险分数"),
        x=risk_types,
        y=["风险等级"],
        color_continuous_scale=["green", "yellow", "orange", "red"]
    )

    fig.update_layout(title="企业风险热力图")
    return to_json(fig)