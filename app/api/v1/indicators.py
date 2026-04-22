"""
指标查询 API - Phase3→Phase6 桥接
GET /api/v1/indicators/{stock_code}
GET /api/v1/indicators/{stock_code}/{year}
GET /api/v1/indicators/
"""
from fastapi import APIRouter, HTTPException
from typing import Optional, List

from app.services.indicator_service import indicator_service

router = APIRouter(prefix="/indicators", tags=["指标查询"])


@router.get("/{stock_code}")
def get_enterprise_indicators(stock_code: str, year: Optional[int] = None):
    """
    查询指定企业的指标数据
    - stock_code: 股票代码（支持6位或4位格式，如002594/2594）
    - year: 可选，按年份过滤（如2022）
    """
    data = indicator_service.get_enterprise_indicators(stock_code, year=year)
    if data is None:
        raise HTTPException(
            status_code=404,
            detail=f"未找到股票代码 {stock_code} 的指标数据"
        )
    return data


@router.get("/{stock_code}/{year}")
def get_enterprise_indicators_by_year(stock_code: str, year: int):
    """按年份查询企业指标"""
    data = indicator_service.get_enterprise_indicators(stock_code, year=year)
    if data is None:
        raise HTTPException(
            status_code=404,
            detail=f"未找到 {stock_code} {year} 年的指标数据"
        )
    return data


@router.get("/")
def list_all_indicators():
    """列出所有企业的指标概览"""
    data = indicator_service.get_all_indicators()
    return {
        "count": len(data),
        "enterprises": data
    }
