# app/api/v1/report_generate.py - 统一LLM服务对接版
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from app.utils.pdf_generator import markdown_to_pdf, PDF_SAVE_DIR
from app.services.llm_service import llm_service
import os, json
from fastapi.responses import FileResponse

router = APIRouter()


@router.post("/upload_and_analyze", summary="上传文件→LLM分析→生成PDF")
async def upload_and_analyze(
        file: UploadFile = File(...),
        report_name: str = Form(default="企业风控分析报告")
):
    """
    核心接口：支持上传TXT/PDF/DOCX文件，调用LLM分析后生成PDF报告
    """
    try:
        # 1. 校验文件类型
        allowed_types = [".txt", ".pdf", ".docx"]
        file_ext = os.path.splitext(file.filename)[1].lower()
        if file_ext not in allowed_types:
            raise HTTPException(status_code=400, detail=f"仅支持{allowed_types}格式文件")

        # 2. 读取文件内容（适配不同格式）
        file_content = ""
        if file_ext == ".txt":
            content = await file.read()
            file_content = content.decode("utf-8", errors="ignore")
        elif file_ext == ".pdf":
            try:
                from PyPDF2 import PdfReader
                reader = PdfReader(file.file)
                file_content = "\n".join([page.extract_text() for page in reader.pages])
            except ImportError:
                raise HTTPException(status_code=400, detail="PDF解析依赖未安装")
        elif file_ext == ".docx":
            try:
                from docx import Document
                doc = Document(file.file)
                file_content = "\n".join([para.text for para in doc.paragraphs])
            except ImportError:
                raise HTTPException(status_code=400, detail="DOCX解析依赖未安装")

        if not file_content.strip():
            raise HTTPException(status_code=400, detail="文件内容为空，请上传有效文件")

        # 3. 调用统一LLM服务分析
        prompt = f"""请严格按照以下要求分析企业风控内容，输出纯JSON格式（无任何多余文字、注释）：

### 分析要求
1. 从文件内容中提取企业核心信息+风险维度；
2. 风险等级仅允许：低/中/高；
3. 风控建议需具体、可落地；
4. 输出必须是标准JSON，无换行、无多余符号。

### 文件内容
{file_content[:2000]}

### 输出格式（必须严格遵守）
{{
    "企业名称": "xxx",
    "成立时间": "xxx",
    "注册资本": "xxx",
    "信用风险": "低/中/高",
    "经营风险": "低/中/高",
    "市场风险": "低/中/高",
    "风控建议": "xxx"
}}"""

        response = await llm_service.chat_completion(
            prompt=prompt,
            system_prompt="你是专业的企业风控分析师，仅输出JSON格式结果",
            temperature=0.1
        )
        llm_text = response.choices[0].message.content.strip()
        if llm_text.startswith("```json"):
            llm_text = llm_text.replace("```json", "").replace("```", "").strip()
        kimi_result = json.loads(llm_text)

        # 4. 用LLM结果生成Markdown
        markdown_content = f"""# {report_name}

## 一、企业基本信息
- 企业名称：{kimi_result.get('企业名称', '未识别')}
- 成立时间：{kimi_result.get('成立时间', '未识别')}
- 注册资本：{kimi_result.get('注册资本', '未识别')}

## 二、风险评估结果
- 信用风险：{kimi_result.get('信用风险', '未识别')}
- 经营风险：{kimi_result.get('经营风险', '未识别')}
- 市场风险：{kimi_result.get('市场风险', '未识别')}

## 三、风控建议
{kimi_result.get('风控建议', '暂无有效建议')}
"""

        # 5. 生成PDF（动态内容，非固定文本）
        pdf_path = markdown_to_pdf(
            markdown_text=markdown_content,
            output_filename=f"{report_name}.pdf"
        )

        # 6. 返回结果
        return {
            "code": 200,
            "message": "文件分析成功，PDF已生成",
            "data": {
                "report_name": report_name,
                "pdf_path": pdf_path,
                "pdf_download_url": f"/api/v1/report/download/{os.path.basename(pdf_path)}",
                "analysis_result": kimi_result
            }
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"处理失败：{str(e)}")


@router.get("/download/{file_name}", summary="下载PDF报告")
async def download_pdf(file_name: str):
    """下载分析生成的PDF文件"""
    file_path = os.path.join(PDF_SAVE_DIR, file_name)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="PDF文件不存在")

    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=file_name
    )


# 兼容旧接口
@router.post("/generate", summary="旧接口（已废弃）")
async def generate_report():
    raise HTTPException(
        status_code=400,
        detail="请使用 /api/v1/report/upload_and_analyze 接口上传文件并调用LLM分析"
    )
