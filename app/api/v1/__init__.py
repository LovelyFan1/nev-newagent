# Core import: must keep
from fastapi import APIRouter

# 1. Initialize main router (variable name must be api_router)
api_router = APIRouter()

# 2. Import all your existing files (include user and risk_insight)
from app.api.v1.auth import router as auth_router
from app.api.v1.user import router as user_router
from app.api.v1.data_query import router as data_query_router
from app.api.v1.enterprise_analysis import router as enterprise_analysis_router
from app.api.v1.file_upload import router as file_upload_router
from app.api.v1.report_generate import router as report_generate_router
from app.api.v1.risk_insight import router as risk_insight_router
from app.api.v1.indicators import router as indicators_router
from app.api.v1.scoring import router as scoring_router
from app.api.v1.agent import router as agent_router

from app.services.enterprise_eval_service import router as enterprise_eval_router

# 3. Register routers (adapt original prefix, avoid conflict)
api_router.include_router(auth_router, tags=["Auth Module"])
api_router.include_router(user_router, tags=["User Module"])
api_router.include_router(data_query_router, tags=["Data Query Module"])
api_router.include_router(enterprise_analysis_router, tags=["Enterprise Analysis Module"])
api_router.include_router(file_upload_router, tags=["File Upload Module"])
api_router.include_router(report_generate_router, tags=["Report Generate Module"])
api_router.include_router(risk_insight_router, tags=["Risk Warning Module"])
api_router.include_router(indicators_router, tags=["Indicator Query Module"])
api_router.include_router(scoring_router, tags=["Scoring Module"])
api_router.include_router(agent_router, tags=["Agent Query Module"])

api_router.include_router(enterprise_eval_router, tags=["Enterprise Evaluation"])

# Verify load
print("[OK] app/api/v1/__init__.py loaded successfully, api_router defined")
