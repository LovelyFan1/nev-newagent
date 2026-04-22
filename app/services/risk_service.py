from typing import Dict, List
from app.services.llm_service import llm_service


class RiskService:
    """风险与机会洞察服务"""

    async def analyze_risk_and_opportunity(
            self,
            enterprise_data: Dict,
            industry_data: Dict,
            market_data: Dict,
            knowledge_docs: List[str]
    ) -> Dict:
        """
        风险与机会分析
        :param enterprise_data: 企业数据
        :param industry_data: 行业数据
        :param market_data: 市场数据
        :param knowledge_docs: 知识库文档
        :return: 分析结果
        """
        # 调用大模型进行风险与机会洞察
        insight_result = await llm_service.risk_and_opportunity_insight(
            enterprise_data=enterprise_data,
            industry_data=industry_data,
            market_data=market_data,
            knowledge_docs=knowledge_docs
        )

        return insight_result


risk_service = RiskService()