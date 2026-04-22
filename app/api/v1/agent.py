from fastapi import APIRouter

from app.schemas.agent import (
    AgentQueryRequest,
    AgentQueryResponse,
    AgentReportRequest,
    AgentReportResponse,
)
from app.services.agent_orchestrator_service import agent_orchestrator_service

router = APIRouter(prefix="/agent", tags=["Agent Query"])


@router.post("/query", response_model=AgentQueryResponse)
async def agent_query(request: AgentQueryRequest) -> AgentQueryResponse:
    return await agent_orchestrator_service.run_query(
        question=request.question,
        time_range=request.time_range,
        session_id=request.session_id,
    )


@router.post("/report", response_model=AgentReportResponse)
async def agent_report(request: AgentReportRequest) -> AgentReportResponse:
    return await agent_orchestrator_service.run_report(
        question=request.question,
        time_range=request.time_range,
        session_id=request.session_id,
        report_template=request.report_template,
    )


@router.get("/sources/{session_id}")
async def agent_sources(session_id: str):
    return agent_orchestrator_service.get_session_sources(session_id)
