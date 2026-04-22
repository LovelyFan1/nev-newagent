from fastapi import APIRouter
from datetime import datetime

# 初始化路由（前缀/risk-insight，标签分类）
router = APIRouter(prefix="/risk-insight", tags=["风险预警"])

# 获取风险预警列表（GET /api/v1/risk-insight/risk-warning）
@router.get("/risk-warning")
def get_risk_warning():
    """获取企业风险预警列表"""
    return {
        "enterprise_count": 120,  # 监控企业总数
        "high_risk_count": 8,      # 高风险企业数
        "medium_risk_count": 20,   # 中风险企业数
        "warning_list": [
            {"enterprise": "测试企业A", "level": "高风险", "reason": "连续3季度净利润亏损", "warning_time": "2024-05-01"},
            {"enterprise": "测试企业B", "level": "中风险", "reason": "资产负债率超过70%", "warning_time": "2024-05-02"},
            {"enterprise": "测试企业C", "level": "低风险", "reason": "经营正常，无异常指标", "warning_time": "2024-05-03"}
        ],
        "update_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

# 测试接口（GET /api/v1/risk-insight/test）
@router.get("/test")
def test_risk_insight():
    """验证风险预警模块路由是否生效"""
    return {"msg": "风险预警模块接口正常", "status": "success"}