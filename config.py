import os

mongo_uri = "mongodb://admin:Xinghuaxin070419@100.82.90.76:27017/"


class Config:
    # SECRET_KEY = os.environ.get('SECRET_KEY') or ""
    USER = os.environ.get('MONGO_USER') or "admin"
    PASSWORD = os.environ.get('MONGO_PWD') or "Xinghuaxin070419"
