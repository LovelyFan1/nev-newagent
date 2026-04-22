from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
import sys
import uvicorn
from app.utils.pdf_generator import PDF_SAVE_DIR

project_root = os.path.abspath(os.path.dirname(__file__))
sys.path.insert(0, project_root)

try:
    from app.api.v1 import api_router
    print("[OK] API router imported - enterprise analysis, LLM analysis, PDF, file upload ready")
except Exception as e:
    print(f"[FAIL] Import failed: {str(e)}")
    raise HTTPException(status_code=500, detail="后端接口加载失败")

app = FastAPI(title="企业风控分析系统 - 完整整合版", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

web_dir = os.path.join(project_root, "web")
if os.path.exists(web_dir):
    app.mount("/web", StaticFiles(directory=web_dir), name="web-frontend")
    print(f"[OK] Frontend mounted: {web_dir}")

app.include_router(api_router, prefix="/api/v1")

class LoginRequest(BaseModel):
    username: str
    password: str

TEST_USER = {"username": "user123", "password": "12345"}

@app.post("/api/login", summary="用户登录接口")
def user_login(req: LoginRequest):
    if req.username != TEST_USER["username"] or req.password != TEST_USER["password"]:
        raise HTTPException(status_code=401, detail="账号/密码错误！")
    return {"access_token": "test_token_2026", "username": req.username, "msg": "登录成功", "code": 200}

@app.get("/api/user/info", summary="获取用户信息")
def get_user_info():
    return {"username": "企业风控管理员", "code": 200}

# ======================= ✅ 修复 PDF 下载接口 =======================
@app.get("/api/v1/report/download/{file_name}", summary="下载PDF报告")
async def download_pdf_report(file_name: str):
    pdf_dir = os.path.abspath(PDF_SAVE_DIR)
    os.makedirs(pdf_dir, exist_ok=True)
    file_path = os.path.join(pdf_dir, file_name)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="PDF文件不存在")
    return FileResponse(
        path=file_path,
        media_type="application/pdf",
        filename=file_name
    )

@app.get("/", summary="登录页面")
def login_page():
    login_path = os.path.join(web_dir, "login.html")
    if os.path.exists(login_path):
        return FileResponse(
            login_path,
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )
    raise HTTPException(status_code=404, detail="登录页不存在")

@app.get("/web/index.html", summary="后台首页")
def index_page():
    index_path = os.path.join(web_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    raise HTTPException(status_code=404, detail="首页不存在")

@app.get("/web/js/{file_name}", summary="前端脚本文件")
def web_js_file(file_name: str):
    if file_name not in {"app.js", "galaxy.js"}:
        raise HTTPException(status_code=404, detail="脚本不存在")
    js_path = os.path.join(web_dir, "js", file_name)
    if not os.path.isfile(js_path):
        raise HTTPException(status_code=404, detail="脚本不存在")
    return FileResponse(
        js_path,
        media_type="application/javascript",
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )

@app.get("/index", summary="首页快捷访问")
def index_shortcut():
    return index_page()

if __name__ == "__main__":
    print("=" * 80)
    print("Enterprise Analysis System - Integrated v2.0")
    print("API Docs: http://127.0.0.1:8001/docs")
    print("PDF Download: /api/v1/report/download/{filename}")
    print("=" * 80)
    uvicorn.run(app=app, host="127.0.0.1", port=8001, reload=False)