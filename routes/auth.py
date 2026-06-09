# routes/auth.py — 鉴权相关路由
import datetime
from typing import Optional

from enums import UserStatus
from global_proxy import request
from decorators import need_login
from route_group import RouteGroup

auth = RouteGroup("auth")


@auth.route("/auth/login")
async def handle_login():
    """处理登录请求"""
    request.server.connection_manager.get_connection_by_id(request.connection_id)
    login_data = request.data
    print(login_data, "in 27")
    userid = login_data.get("userid")
    password = login_data.get("password")
    login_data.get("device_id", "")

    if not userid or not password:
        return {
            "endpoint": "/auth/login_response",
            "data": {"message": "用户名和密码不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    user = await request.server.user_manager.get_user_by_id(userid)
    if not user:
        return {
            "endpoint": "/auth/login_response",
            "data": {"message": "用户不存在", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not await request.server.user_manager.verify_password(user.user_id, password):
        return {
            "endpoint": "/auth/login_response",
            "data": {"message": "密码错误", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    token = request.server.jwt_manager.create_token(user.user_id, user.username)
    await request.server.connection_manager.authenticate_connection(request.connection_id, user.user_id)

    user.status = UserStatus.ONLINE
    user.last_seen = int(datetime.datetime.now().timestamp())

    response = {
        "endpoint": "/auth/login_response",
        "data": {
            "user_id": user.user_id,
            "username": user.username,
            "nickname": user.nickname,
            "token": token,
            "expires_in": 86400,
            "user_info": {
                "avatar": user.avatar,
                "department": user.department,
                "status": user.status.value,
                "last_seen": user.last_seen
            }
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }

    if request.connection_id:
        response["request_id"] = request.connection_id

    return response


@auth.route("/auth/logout")
@need_login
async def handle_logout():
    """处理登出请求"""
    connection = request.server.connection_manager.get_connection_by_id(request.connection_id)
    if not connection or not connection.authenticated:
        return {
            "endpoint": "/error",
            "data": {"message": "未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    token = request.data.get("data", {}).get("token")
    if token:
        request.server.jwt_manager.revoke_token(token)

    await request.server.cleanup_connection(request.connection_id)

    return {
        "endpoint": "/auth/logout_response",
        "data": {"message": "登出成功"},
        "code": 200
    }


@auth.route("/auth/verify")
async def handle_token_verify():
    """验证Token"""
    self = request.server
    data = request.data
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection:
        return

    token = data.get("data", {}).get("token")
    if not token:
        await self.send_error(connection.websocket,
                              "Token不能为空", 400, request_id)
        return

    payload = self.jwt_manager.verify_token(token)

    response = {
        "endpoint": "/auth/verify_response",
        "data": {
            "valid": payload is not None,
            "payload": payload
        },
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)
