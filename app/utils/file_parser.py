import pdfplumber
from docx import Document

def parse_pdf(file_path: str) -> str:
    """解析PDF文件内容"""
    content = ""
    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                page_content = page.extract_text()
                if page_content:
                    content += page_content + "\n"
    except Exception as e:
        raise Exception(f"PDF解析失败: {str(e)}")
    return content

def parse_docx(file_path: str) -> str:
    """解析DOCX文件内容"""
    content = ""
    try:
        doc = Document(file_path)
        for para in doc.paragraphs:
            if para.text:
                content += para.text + "\n"
    except Exception as e:
        raise Exception(f"DOCX解析失败: {str(e)}")
    return content