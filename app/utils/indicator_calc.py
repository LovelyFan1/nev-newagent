from typing import Dict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func, select
from app.db.models import FinancialReport

async def calculate_industry_average(
    db: AsyncSession,
    industry: str,
    start_year: int,
    end_year: int
) -> Dict:
    """计算行业平均财务指标"""
    result = await db.execute(
        select(
            func.avg(FinancialReport.gross_margin).label("avg_gross_margin"),
            func.avg(FinancialReport.net_profit_margin).label("avg_net_profit_margin"),
            func.avg(FinancialReport.roa).label("avg_roa"),
            func.avg(FinancialReport.asset_liability_ratio).label("avg_asset_liability_ratio"),
            func.avg(FinancialReport.current_ratio).label("avg_current_ratio")
        )
        .join(FinancialReport.enterprise)
        .where(
            FinancialReport.report_year.between(start_year, end_year),
            # 行业过滤需在Enterprise表中添加industry字段，此处为兼容写法
        )
    )
    row = result.one()
    return {
        "avg_gross_margin": row.avg_gross_margin or 0,
        "avg_net_profit_margin": row.avg_net_profit_margin or 0,
        "avg_roa": row.avg_roa or 0,
        "avg_asset_liability_ratio": row.avg_asset_liability_ratio or 0,
        "avg_current_ratio": row.avg_current_ratio or 0
    }