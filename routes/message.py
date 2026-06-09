# routes/message.py — 消息相关路由
import datetime
import uuid
from typing import Optional

from enums import MessageType
from global_proxy import request
from decorators import need_login
from route_group import RouteGroup

message = RouteGroup("message")


@message.route("/message/send")
@need_login
async def handle_message_send():
    """发送私聊消息"""
    self = request.server
    data = request.data
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection or not connection.authenticated:
        await self.send_error(connection.websocket, "未登录", 401, request_id)
        return

    msg_data = data
    receiver_id = msg_data.get("receiver_id")
    message_type = msg_data.get("type", MessageType.TEXT.value)
    content = msg_data.get("content", {})
    client_msg_id = msg_data.get("client_msg_id")

    if not receiver_id:
        await self.send_error(connection.websocket, "接收者ID不能为空", 400, request_id)
        return

    receiver = await self.user_manager.get_user_by_id(receiver_id)
    if not receiver:
        await self.send_error(connection.websocket, "接收者不存在", 404, request_id)
        return

    sender_id = connection.user_id
    sender = await self.user_manager.get_user_by_id(sender_id)

    message_id = str(uuid.uuid4())
    timestamp = int(datetime.datetime.now().timestamp())

    receive_message = {
        "endpoint": "/message/receive",
        "data": {
            "message_id": message_id,
            "sender_id": sender_id,
            "sender_info": {
                "user_id": sender_id,
                "username": sender.username,
                "nickname": sender.nickname,
                "avatar": sender.avatar
            },
            "receiver_id": receiver_id,
            "type": message_type,
            "content": content,
            "timestamp": timestamp,
            "client_msg_id": client_msg_id
        }
    }

    delivered = False
    if self.connection_manager.is_user_online(receiver_id):
        delivered = await self.push_message_to_user(receiver_id, receive_message)

    response = {
        "endpoint": "/message/send_response",
        "data": {
            "client_msg_id": client_msg_id,
            "server_msg_id": message_id,
            "delivered": delivered,
            "timestamp": timestamp,
            "message_id": message_id
        },
        "code": 200 if delivered else 202
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)
    await self.message_manager.save_private_message({
        "message_id": message_id,
        "sender_id": sender_id,
        "receiver_id": receiver_id,
        "type": "text",
        "content": content,
        "timestamp": timestamp,
        "client_msg_id": msg_data['client_msg_id'],
        "delivered": False,
        "read": False,
        "created_at": datetime.datetime.now(),
        "is_group": False
    })

    if not delivered:
        await self.offline_store.add_offline_message(receiver_id, receive_message)
        self.logger.info(f"消息 {message_id} 存储为离线消息，接收者: {receiver_id}")


@message.route("/message/read_receipt")
async def handle_message_read_receipt():
    """处理已读回执"""
    self = request.server
    data = request.data
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection or not connection.authenticated:
        await self.send_error(connection.websocket, "未登录", 401, request_id)
        return

    receipt_data = data.get("data", {})
    sender_id = receipt_data.get("sender_id")
    message_ids = receipt_data.get("message_ids", [])

    if not message_ids:
        await self.send_error(connection.websocket, "消息ID列表不能为空", 400, request_id)
        return

    if sender_id and self.connection_manager.is_user_online(sender_id):
        receipt_message = {
            "endpoint": "/message/read_receipt",
            "data": {
                "user_id": connection.user_id,
                "message_ids": message_ids,
                "timestamp": int(datetime.datetime.now().timestamp())
            }
        }
        await self.push_message_to_user(sender_id, receipt_message)

    response = {
        "endpoint": "/message/read_receipt_response",
        "data": {"success": True, "count": len(message_ids)},
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)


@message.route("/message/typing")
@need_login
async def handle_message_typing():
    """处理正在输入状态"""
    self = request.server
    data = request.data
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    typing_data = data.get("data", {})
    receiver_id = typing_data.get("receiver_id")
    is_typing = typing_data.get("is_typing", False)

    if not receiver_id:
        await self.send_error(connection.websocket, "接收者ID不能为空", 400, request_id)
        return

    if self.connection_manager.is_user_online(receiver_id):
        typing_message = {
            "endpoint": "/message/typing",
            "data": {
                "sender_id": connection.user_id,
                "is_typing": is_typing,
                "timestamp": int(datetime.datetime.now().timestamp())
            }
        }
        await self.push_message_to_user(receiver_id, typing_message)

    response = {
        "endpoint": "/message/typing_response",
        "data": {"success": True, "receiver_id": receiver_id, "is_typing": is_typing},
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)


@message.route('/history/get')
@need_login
async def handle_history_get():
    """获取聊天历史消息"""
    self = request.server
    data = request.data
    user_id = data["target_id"]

    if data['target_type'] == "user":
        messages = await self.message_manager.get_private_messages(
            user1_id=self.jwt_manager.get_user_id_from_token(data["token"]),
            user2_id=user_id,
            start_time=data.get("start_time"),
            limit=data.get('limit', 50),
            end_time=data.get("end_time"),
        )
    else:
        messages = await self.message_manager.get_group_messages(
            group_id=data["target_id"],
            start_time=data.get("start_time"),
            limit=data.get('limit', 50),
            end_time=data.get("end_time"),
        )

    return {
        "endpoint": "/history/get_response",
        "data": {
            "messages": messages,
            "has_more": False,
            "last_msg_id": messages[-1]["message_id"] if len(messages) > 0 else None
        }
    }
