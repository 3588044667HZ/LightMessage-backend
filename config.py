import os
from dotenv import load_dotenv

# 加载 .env 文件（如存在）
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

mongo_uri = "mongodb://admin:Xinghuaxin070419@100.82.90.76:27017/"

# 从 .env 读取 BASE_URL，自动补全 http:// 前缀
_base_url = os.environ.get("BASE_URL", "127.0.0.1:8080")
if not _base_url.startswith("http"):
    _base_url = f"http://{_base_url}"
base_url = _base_url


class Config:
    # SECRET_KEY = os.environ.get('SECRET_KEY') or ""
    USER = os.environ.get('MONGO_USER') or "admin"
    PASSWORD = os.environ.get('MONGO_PWD') or "Xinghuaxin070419"
