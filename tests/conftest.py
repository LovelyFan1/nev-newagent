"""
pytest 入口：默认关闭 AkShare，避免测试依赖外网与长超时。
需要集成测试 AkShare 时：ENABLE_AKSHARE=true pytest ...
"""
import os

os.environ["ENABLE_AKSHARE"] = "false"
