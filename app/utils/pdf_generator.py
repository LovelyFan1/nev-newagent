# app/utils/pdf_generator.py - Kimi适配版（中文不乱码）
# reportlab安装失败时使用fallback

import os

# 尝试导入reportlab，失败则用fallback
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from reportlab.lib.units import inch
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

try:
    import markdown2
    HAS_MARKDOWN = True
except ImportError:
    HAS_MARKDOWN = False

PDF_SAVE_DIR = os.path.join(os.path.dirname(__file__), '..', 'uploads')

# 注册中文字体（如果reportlab可用）
if HAS_REPORTLAB:
    try:
        import platform
        system = platform.system()
        if system == 'Windows':
            font_paths = [
                'C:/Windows/Fonts/simhei.ttf',
                'C:/Windows/Fonts/msyh.ttc',
                'C:/Windows/Fonts/simsun.ttc',
            ]
        elif system == 'Darwin':
            font_paths = ['/System/Library/Fonts/STHeiti Light.ttc', '/System/Library/Fonts/Hiragino Sans GB.ttc']
        else:
            font_paths = ['/usr/share/fonts/truetype/wqy/wqy-microhei.ttc', '/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf']

        for fp in font_paths:
            if os.path.exists(fp):
                pdfmetrics.registerFont(TTFont('Chinese', fp))
                break
    except Exception:
        pass


def markdown_to_pdf(markdown_text: str, output_filename: str = None) -> str:
    """将Markdown转换为PDF"""
    global PDF_SAVE_DIR

    if not HAS_REPORTLAB:
        # Fallback: 保存为txt
        if output_filename is None:
            output_filename = f"report_{os.urandom(4).hex()}.txt"
        if not os.path.isabs(output_filename):
            PDF_SAVE_DIR = os.path.abspath(PDF_SAVE_DIR)
            os.makedirs(PDF_SAVE_DIR, exist_ok=True)
            output_path = os.path.join(PDF_SAVE_DIR, output_filename)
        else:
            output_path = output_filename

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(markdown_text)
        return output_path

    # 真实PDF生成（reportlab）
    if output_filename is None:
        output_filename = f"report_{os.urandom(4).hex()}.pdf"

    if not os.path.isabs(output_filename):
        PDF_SAVE_DIR = os.path.abspath(PDF_SAVE_DIR)
        os.makedirs(PDF_SAVE_DIR, exist_ok=True)
        output_path = os.path.join(PDF_SAVE_DIR, output_filename)
    else:
        output_path = output_filename

    # 转换markdown到html，再生成PDF
    if HAS_MARKDOWN:
        html_text = markdown2.markdown(markdown_text)
    else:
        html_text = f"<pre>{markdown_text}</pre>"

    # 简化PDF（不做复杂排版）
    doc = SimpleDocTemplate(output_path, pagesize=A4)
    styles = getSampleStyleSheet()

    # 尝试用中文字体
    try:
        style = ParagraphStyle('Chinese', fontName='Chinese', fontSize=10)
    except Exception:
        style = styles['Normal']

    story = []
    for line in markdown_text.split('\n'):
        if line.strip():
            story.append(Paragraph(line, style))
            story.append(Spacer(1, 0.1 * inch))

    doc.build(story)
    return output_path


if __name__ == "__main__":
    test_md = "# Test Report\n\n## BYD Analysis\n\n- ROE: 15.08%\n- Risk: YELLOW\n\n"
    path = markdown_to_pdf(test_md)
    print(f"PDF saved to: {path}")