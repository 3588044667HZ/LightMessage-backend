# routes/message.py — 消息相关路由
import datetime
import uuid
from typing import Optional

from enums import MessageType, GroupStatus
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


@message.route("/recall_msg")
@need_login
async def handle_recall_msg():
    """撤回消息

    请求参数 data:
        msg_id:     消息ID
        type:       "group" 或 "private"
        session_id: 群组ID（g_xxxxx）或用户ID（私聊对方的uid）

    群管理员撤回无时间限制；普通用户撤回需在2分钟内。
    """
    self = request.server
    data = request.data
    connection_id = request.connection_id

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection or not connection.authenticated:
        await self.send_error(connection.websocket, "未登录", 401)
        return

    msg_id = data.get("msg_id")
    msg_type = data.get("type")          # "group" | "private"
    session_id = data.get("session_id")  # g_xxxxx 或 uid

    if not msg_id or not msg_type or not session_id:
        await self.send_error(connection.websocket, "缺少必要参数（msg_id/type/session_id）", 400)
        return

    if msg_type not in ("group", "private"):
        await self.send_error(connection.websocket, "type 参数无效，必须为 group 或 private", 400)
        return

    user_id = connection.user_id
    now_ts = int(datetime.datetime.now().timestamp())
    RECALL_TIME_LIMIT = 120  # 普通用户撤回时间限制（秒）

    # ---- 查询消息 ----
    msg_record = await self.message_manager.get_message_by_id(msg_id)
    if not msg_record:
        await self.send_error(connection.websocket, "消息不存在", 404)
        return

    if msg_record.get("recalled"):
        await self.send_error(connection.websocket, "消息已被撤回", 400)
        return

    # ---- 权限校验 ----
    if msg_type == "group":
        group_id = session_id
        # 消息必须属于该群
        if msg_record.get("group_id") != group_id:
            await self.send_error(connection.websocket, "消息不属于该群组", 400)
            return

        group_manager = self.group_manager
        # 检查群是否存在且活跃
        grp = await group_manager.get_group(group_id)
        if not grp or grp.status != GroupStatus.ACTIVE:
            await self.send_error(connection.websocket, "群组不存在或已解散", 404)
            return

        # 检查操作者是否是群成员
        if not await group_manager.is_member(group_id, user_id):
            await self.send_error(connection.websocket, "您不是该群成员", 403)
            return

        user_role = await group_manager.get_member_role(group_id, user_id)

        # 管理员/群主：无时间限制
        is_admin = user_role and user_role.value in ("admin", "owner")
        if not is_admin:
            # 普通成员只能撤回自己的消息
            if msg_record.get("sender_id") != user_id:
                await self.send_error(connection.websocket, "只能撤回自己发送的消息", 403)
                return
            # 2分钟时间限制
            if now_ts - msg_record.get("timestamp", 0) > RECALL_TIME_LIMIT:
                await self.send_error(connection.websocket, "已超过2分钟撤回时限", 400)
                return

    else:  # private
        # 只能撤回自己发送的消息
        if msg_record.get("sender_id") != user_id:
            await self.send_error(connection.websocket, "只能撤回自己发送的消息", 403)
            return
        # 2分钟时间限制
        if now_ts - msg_record.get("timestamp", 0) > RECALL_TIME_LIMIT:
            await self.send_error(connection.websocket, "已超过2分钟撤回时限", 400)
            return

    # ---- 标记撤回 ----
    success = await self.message_manager.recall_message(msg_id)
    if not success:
        await self.send_error(connection.websocket, "撤回失败", 500)
        return

    # ---- 清理离线存储中的该消息 ----
    await self.offline_store.remove_offline_message(msg_id)

    # ---- 构建撤回事件 ----
    recall_event = {
        "endpoint": "/recall_msg_event",
        "data": {
            "uid": user_id,
            "type": msg_type,
            "msg_id": msg_id,
            "timestamp": now_ts
        }
    }

    # ---- 推送撤回事件 ----
    if msg_type == "group":
        # 只通知群成员（在线），不通知所有好友
        members = await self.group_manager.get_group_members(session_id)
        for member in members:
            if self.connection_manager.is_user_online(member.user_id):
                await self.push_message_to_user(member.user_id, recall_event)
    else:
        # 私聊：发送给对方（session_id 即对方的 uid）
        try:
            target_uid = int(session_id)
        except (ValueError, TypeError):
            await self.send_error(connection.websocket, "session_id 格式无效", 400)
            return
        if self.connection_manager.is_user_online(target_uid):
            await self.push_message_to_user(target_uid, recall_event)

    # ---- 返回成功响应 ----
    response = {
        "endpoint": "/recall_msg_response",
        "data": {
            "success": True,
            "msg_id": msg_id,
            "timestamp": now_ts
        },
        "code": 200
    }
    await self.send_message(connection.websocket, response)
