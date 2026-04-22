from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
import sys

# 项目根目录（含 web/）：.../比赛项目1.1
_app_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(_app_dir)
sys.path.insert(0, project_root)

# 核心：不兜底！直接导入api_router（报错则明确显示问题）
from app.api.v1 import api_router

print("[OK] api routes loaded (no fallback)")

# 初始化FastAPI
app = FastAPI(title="企业风控分析系统", version="1.0")

# 跨域配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

web_dir = os.path.join(project_root, "web")
if os.path.isdir(web_dir):
    app.mount("/web", StaticFiles(directory=web_dir), name="web")

# 注册路由（你的原有路由体系）
app.include_router(api_router, prefix="/api/v1")


class LoginRequest(BaseModel):
    username: str
    password: str


# 与 final_login.py 保持一致，供 web/login.html 使用
TEST_USER = {"username": "user123", "password": "12345"}


@app.post("/api/login", summary="用户登录")
def user_login(req: LoginRequest):
    if req.username != TEST_USER["username"] or req.password != TEST_USER["password"]:
        raise HTTPException(status_code=401, detail="账号/密码错误！")
    return {
        "access_token": "test_token_2026",
        "username": req.username,
        "msg": "登录成功",
        "code": 200,
    }


@app.get("/", summary="登录页（根路径进入系统）")
def login_page():
    login_path = os.path.join(web_dir, "login.html")
    if os.path.isfile(login_path):
        return FileResponse(
            login_path,
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )
    raise HTTPException(
        status_code=404,
        detail="未找到 web/login.html，请确认前端文件已放入项目 web 目录",
    )


@app.get("/health")
def health_check():
    return {"status": "ok", "msg": "服务正常，所有功能可用"}

# 单进程启动（换端口为8001，避免8000冲突）
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8001,  # 换端口，避开8000占用问题
        reload=False,
        workers=1
    )