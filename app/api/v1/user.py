from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

# 初始化路由（前缀/user，标签分类）
router = APIRouter(prefix="/user", tags=["用户"])

# 定义用户信息模型
class UserInfo(BaseModel):
    username: str
    full_name: str = None
    email: str = None

# 获取当前用户信息（GET /api/v1/user/me）
@router.get("/me")
def get_current_user():
    """获取当前登录用户信息"""
    return {
        "username": "user123",
        "full_name": "测试用户",
        "email": "user123@test.com",
        "role": "普通用户"
    }

# 修改用户信息（POST /api/v1/user/update）
@router.post("/update")
def update_user_info(user_info: UserInfo):
    """修改用户信息"""
    if not user_info.username:
        raise HTTPException(status_code=400, detail="用户名不能为空")
    return {
        "msg": "用户信息修改成功",
        "data": user_info
    }

# 测试接口（GET /api/v1/user/test）
@router.get("/test")
def test_user():
    """验证用户模块路由是否生效"""
    return {"msg": "用户模块接口正常", "status": "success"}