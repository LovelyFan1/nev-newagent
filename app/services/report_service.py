from typing import Dict, List
from app.services.llm_service import llm_service
# 新增：导入PDF生成工具
from app.utils.pdf_generator import markdown_to_pdf

class ReportService:
    """报告生成服务"""

    async def generate_custom_report(
            self,
            report_type: str,
            report_name: str,
            enterprise_data: List[Dict],
            industry_data: Dict,
            analysis_result: Dict,
            risk_insight: Dict,
            user_role: str,
            # --------------------------
            # 新增：可选参数，控制是否生成PDF
            # --------------------------
            generate_pdf: bool = False
    ) -> Dict:
        """
        生成定制化报告
        :param report_type: 报告类型
        :param report_name: 报告名称
        :param enterprise_data: 企业数据
        :param industry_data: 行业数据
        :param analysis_result: 运营分析结果
        :param risk_insight: 风险洞察结果
        :param user_role: 用户角色
        :param generate_pdf: 是否生成PDF文件（新增）
        :return: 报告内容 + PDF路径（如果生成）
        """
        # 调用大模型生成报告（原有逻辑，完全没变）
        report_result = await llm_service.generate_custom_report(
            report_type=report_type,
            report_name=report_name,
            enterprise_data=enterprise_data,
            industry_data=industry_data,
            analysis_result=analysis_result or {},
            risk_insight=risk_insight or {},
            user_role=user_role
        )
        # 新增：如果需要生成PDF，则调用工具生成
        if generate_pdf:
            pdf_path, pdf_file_name = markdown_to_pdf(
                markdown_content=report_result["report_content"],
                report_name=report_name
            )
            report_result["pdf_file_path"] = pdf_path
            report_result["pdf_file_name"] = pdf_file_name

        return report_result

report_service = ReportService()