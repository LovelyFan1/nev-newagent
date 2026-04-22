from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse

# HTTP异常处理
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "message": exc.detail},
    )

# 全局通用异常处理
async def general_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"code": 500, "message": f"服务器内部错误：{str(exc)}"},
    )