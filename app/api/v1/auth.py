from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
# 注意：你的文件里用的是 app.api.deps.get_db，要和这个路径匹配
from app.api.deps import get_db
from app.core.security import create_access_token, verify_password
from app.db.models import User

# 移除 prefix="/auth"（总路由里已经加了，避免重复）
router = APIRouter(tags=["认证"])

class LoginRequest(BaseModel):
    username: str
    password: str

@router.post("/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == req.username).first()
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="账号或密码错误")

    token = create_access_token(data={"sub": str(user.id)})
    return {
        "access_token": token,
        "token_type": "bearer",
        "username": user.username,
        "role": user.role,
        "msg": "登录成功"
    }

@router.post("/logout")
def logout():
    return {"msg": "退出成功"}

@router.get("/test")
def test_auth():
    return {"msg": "认证模块正常"}