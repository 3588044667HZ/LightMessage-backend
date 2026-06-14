# routes/system.py — 系统、心跳、离线消息路由
import datetime
from typing import Optional

from global_proxy import request
from decorators import need_login
from route_group import RouteGroup

system = RouteGroup("system")


@system.route("/heartbeat")
async def handle_heartbeat():
    """处理心跳"""
    self = request.server
    data = request.data
    connection_id = request.connection_id
    request_id: Optional[str] = None

    self.connection_manager.update_heartbeat(connection_id)

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if connection:
        heartbeat_data = data.get("data", {})
        client_timestamp = heartbeat_data.get("timestamp")

        response = {
            "endpoint": "/heartbeat_response",
            "data": {
                "server_timestamp": int(datetime.datetime.now().timestamp()),
                "client_timestamp": client_timestamp,
                "status": "alive"
            },
            "code": 200
        }

        if request_id:
            response["request_id"] = request_id

        await self.send_message(connection.websocket, response)


@system.route("/system/info")
async def handle_system_info():
    """处理系统信息请求"""
    self = request.server
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection:
        return

    conn_stats = self.connection_manager.get_connection_stats()

    response = {
        "endpoint": "/system/info_response",
        "data": {
            "server_time": int(datetime.datetime.now().timestamp()),
            "heartbeat_interval": self.heartbeat_interval,
            "heartbeat_timeout": self.heartbeat_timeout,
            "connection_stats": conn_stats,
            "total_users": len(list(self.user_manager.db.find({})))
        },
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)


@system.route("/offline/get")
@need_login
async def handle_offline_get():
    """获取离线消息"""
    user_id = request.user_id
    if not user_id:
        return {
            "endpoint": "/offline/get_response",
            "data": {"message": "未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    messages = await request.server.offline_store.get_offline_messages(user_id)
    await request.server.offline_store.clear_offline_messages(user_id)
    return {
        "endpoint": "/offline/get_response",
        "data": {"messages": messages, "count": len(messages)}
    }


@system.route("/notice/get")
@need_login
async def handle_notice_get():
    """获取通知消息（好友申请、群邀请、拒绝通知等）"""
    user_id = request.user_id
    if not user_id:
        return {
            "endpoint": "/notice/get_response",
            "data": {"message": "未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    notices = await request.server.offline_store.get_notices(user_id)
    await request.server.offline_store.clear_notices(user_id)
    return {
        "endpoint": "/notice/get_response",
        "data": {"notices": notices, "count": len(notices)}
    }
