from fastapi import APIRouter, UploadFile, File, HTTPException
import os
import uuid

# 初始化路由（前缀/file-upload，标签分类）
router = APIRouter(prefix="/file-upload", tags=["文件上传"])

# 上传目录（自动创建）
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


# 文件上传接口（POST /api/v1/file-upload/upload）
@router.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    """文件上传接口（支持Excel/CSV/PDF）"""
    # 校验文件类型
    ALLOWED_TYPES = ["application/pdf", "application/vnd.ms-excel", "text/csv"]
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=400, detail="仅支持PDF/Excel/CSV格式文件")

    # 生成唯一文件名
    file_ext = file.filename.split(".")[-1]
    file_name = f"{uuid.uuid4()}.{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, file_name)

    # 保存文件
    with open(file_path, "wb") as f:
        f.write(await file.read())

    return {
        "filename": file.filename,
        "saved_name": file_name,
        "file_path": file_path,
        "msg": "文件上传成功"
    }


# 测试接口（GET /api/v1/file-upload/test）
@router.get("/test")
def test_file_upload():
    """验证文件上传模块路由是否生效"""
    return {"msg": "文件上传模块接口正常", "status": "success"}