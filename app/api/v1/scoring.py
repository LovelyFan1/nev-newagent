"""
评分查询 API - 消费 IndicatorService + ScoringService
GET /api/v1/scoring/rank
GET /api/v1/scoring/{stock_code}
"""
from fastapi import APIRouter, HTTPException
from typing import Optional

from app.services.scoring_service import scoring_service

router = APIRouter(prefix="/scoring", tags=["评分查询"])


@router.get("/rank")
def rank_enterprises(year: Optional[int] = None):
    """
    所有企业综合评分排行
    - year: 可选，按年份过滤
    """
    results = scoring_service.rank_all(year=year)
    if not results:
        raise HTTPException(status_code=404, detail="无企业评分数据")

    return {
        "count": len(results),
        "ranking": results
    }


@router.get("/{stock_code}")
def score_enterprise(stock_code: str, year: Optional[int] = None):
    """
    单个企业综合评分
    - stock_code: 股票代码（支持6位或4位）
    - year: 可选，按年份过滤
    """
    result = scoring_service.score_enterprise(stock_code, year=year)
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"未找到股票代码 {stock_code} 的评分数据"
        )
    return result
