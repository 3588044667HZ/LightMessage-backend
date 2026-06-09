# routes/__init__.py
from routes.auth import auth
from routes.contacts import contacts
from routes.message import message
from routes.system import system
from routes.group import group
from routes.media import media

# 所有路由组，供 router.py 统一注册
all_groups = [auth, contacts, message, system, group, media]
