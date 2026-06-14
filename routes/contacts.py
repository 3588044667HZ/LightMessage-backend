# routes/contacts.py — 联系人相关路由
import datetime
import uuid
from typing import Optional, Dict

from enums import UserStatus
from global_proxy import request
from decorators import need_login
from route_group import RouteGroup

contacts = RouteGroup("contacts")

# 待处理的好友申请 {invitation_id: {from_user_id, to_user_id, message, created_at}}
_pending_requests: Dict[str, dict] = {}


@contacts.route("/contacts/list")
@need_login
async def handle_contacts_list():
    """获取联系人列表"""
    self = request.server
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    user_id = connection.user_id
    contacts_data = []

    user_contacts = await self.user_manager.get_user_contacts(user_id)
    for contact in user_contacts:
        is_online = self.connection_manager.is_user_online(contact.user_id)
        status = UserStatus.ONLINE if is_online else UserStatus.OFFLINE

        contacts_data.append({
            "user_id": contact.user_id,
            "username": contact.username,
            "nickname": contact.nickname,
            "avatar": contact.avatar,
            "status": status.value,
            "last_seen": contact.last_seen,
            "department": contact.department,
            "tags": contact.tags
        })

    response = {
        "endpoint": "/contacts/list_response",
        "data": {"contacts": contacts_data, "count": len(contacts_data)},
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    return response


@contacts.route("/contacts/search")
@need_login
async def handle_contacts_search():
    """搜索用户"""
    self = request.server
    data = request.data
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection or not connection.authenticated:
        await self.send_error(connection.websocket, "未登录", 401, request_id)
        return

    search_data = data.get("data", {})
    keyword = search_data.get("keyword", "")
    limit = search_data.get("limit", 20)

    if not keyword or len(keyword.strip()) < 2:
        await self.send_error(connection.websocket, "搜索关键词至少2个字符", 400, request_id)
        return

    users = await self.user_manager.search_users(keyword, limit)
    users_data = []

    for user in users:
        is_online = self.connection_manager.is_user_online(user.user_id)
        status = UserStatus.ONLINE if is_online else UserStatus.OFFLINE

        users_data.append({
            "user_id": user.user_id,
            "username": user.username,
            "nickname": user.nickname,
            "avatar": user.avatar,
            "status": status.value,
            "last_seen": user.last_seen,
            "department": user.department,
            "tags": user.tags
        })

    response = {
        "endpoint": "/contacts/search_response",
        "data": {"users": users_data, "keyword": keyword, "count": len(users_data)},
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)


@contacts.route("/contacts/add")
@need_login
async def handle_contacts_add():
    """添加联系人"""
    self = request.server
    data = request.data
    connection_id = request.connection_id
    request_id: Optional[str] = None

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection or not connection.authenticated:
        await self.send_error(connection.websocket, "未登录", 401, request_id)
        return

    add_data = data.get("data", {})
    target_user_id = add_data.get("target_user_id")
    add_data.get("message", "")

    if not target_user_id:
        await self.send_error(connection.websocket, "目标用户ID不能为空", 400, request_id)
        return

    target_user = await self.user_manager.get_user_by_id(target_user_id)
    if not target_user:
        await self.send_error(connection.websocket, "目标用户不存在", 404, request_id)
        return

    user_id = connection.user_id
    user = await self.user_manager.get_user_by_id(user_id)

    # 双向添加联系人（持久化到数据库）
    await self.user_manager.add_contact(user_id, target_user_id)
    await self.user_manager.add_contact(target_user_id, user_id)

    response = {
        "endpoint": "/contacts/add_response",
        "data": {"success": True, "user_id": target_user_id, "nickname": target_user.nickname},
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)


@contacts.route("/friend_request")
@need_login
async def handle_friend_request():
    """
    发送好友申请。

    请求 data:
        id:     目标用户 ID
        reason: 申请理由

    服务端生成 invitation_id，向目标用户推送好友申请通知。
    """
    self = request.server
    data = request.data
    connection_id = request.connection_id

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection or not connection.authenticated:
        return {
            "endpoint": "/error",
            "data": {"message": "未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    user_id = connection.user_id
    target_user_id = data.get("id")
    reason = data.get("reason", "")

    if not target_user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "目标用户ID (id) 不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if target_user_id == user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "不能添加自己为好友", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    target_user = await self.user_manager.get_user_by_id(target_user_id)
    if not target_user:
        return {
            "endpoint": "/error",
            "data": {"message": "目标用户不存在", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    sender = await self.user_manager.get_user_by_id(user_id)

    # 检查是否已经是好友
    if target_user_id in sender.contact_list:
        return {
            "endpoint": "/error",
            "data": {"message": "对方已经是您的好友", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    # 生成邀请 ID
    invitation_id = f"fr_{uuid.uuid4().hex[:12]}"
    timestamp = int(datetime.datetime.now().timestamp())

    # 存入待处理队列
    _pending_requests[invitation_id] = {
        "from_user_id": user_id,
        "to_user_id": target_user_id,
        "reason": reason,
        "created_at": timestamp
    }

    # 推送好友申请通知给目标用户
    notification = {
        "endpoint": "/friend_request/receive",
        "data": {
            "invitation_id": invitation_id,
            "from_user_id": user_id,
            "from_nickname": sender.nickname,
            "from_avatar": sender.avatar,
            "reason": reason,
            "timestamp": timestamp
        }
    }

    delivered = False
    if self.connection_manager.is_user_online(target_user_id):
        delivered = await self.push_message_to_user(target_user_id, notification)

    if not delivered:
        await self.offline_store.add_notice(target_user_id, notification)

    return {
        "endpoint": "/friend_request_response",
        "data": {
            "success": True,
            "invitation_id": invitation_id,
            "target_user_id": target_user_id,
            "delivered": delivered,
            "message": "好友申请已发送"
        },
        "code": 200,
        "timestamp": timestamp
    }


@contacts.route("/friend_request_resp")
@need_login
async def handle_friend_request_resp():
    """
    响应好友申请（同意 / 拒绝）。

    请求 data:
        invitation_id: 邀请 ID
        accept:        true=同意, false=拒绝
        reason:        拒绝原因（可选，仅 accept=false 时有效）

    同意 → 双向添加联系人（写入数据库）
    拒绝 → 向申请者推送 /friend_request_reject 通知（含原因）
    """
    self = request.server
    data = request.data
    connection_id = request.connection_id

    connection = self.connection_manager.get_connection_by_id(connection_id)
    if not connection or not connection.authenticated:
        return {
            "endpoint": "/error",
            "data": {"message": "未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    user_id = connection.user_id
    invitation_id = data.get("invitation_id")
    accept = data.get("accept")
    reason = data.get("reason", "")

    if not invitation_id:
        return {
            "endpoint": "/error",
            "data": {"message": "邀请ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if accept is None:
        return {
            "endpoint": "/error",
            "data": {"message": "accept 字段不能为空 (true/false)", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    pending = _pending_requests.get(invitation_id)
    if not pending:
        return {
            "endpoint": "/error",
            "data": {"message": "邀请不存在或已过期", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    # 验证：只有被邀请者本人可以响应
    if pending["to_user_id"] != user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "您不是该邀请的接收者", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    from_user_id = pending["from_user_id"]
    timestamp = int(datetime.datetime.now().timestamp())

    # 从待处理队列移除
    _pending_requests.pop(invitation_id, None)

    responder = await self.user_manager.get_user_by_id(user_id)

    if accept:
        # ===== 同意：双向添加联系人（持久化到数据库） =====
        await self.user_manager.add_contact(from_user_id, user_id)
        await self.user_manager.add_contact(user_id, from_user_id)

        return {
            "endpoint": "/friend_request_resp_response",
            "data": {
                "success": True,
                "invitation_id": invitation_id,
                "accepted": True,
                "message": "已接受好友申请"
            },
            "code": 200,
            "timestamp": timestamp
        }
    else:
        # ===== 拒绝：向申请者推送 /friend_request_reject 通知 =====
        reject_notification = {
            "endpoint": "/friend_request_reject",
            "data": {
                "invitation_id": invitation_id,
                "user_id": user_id,
                "nickname": responder.nickname,
                "reason": reason,
                "timestamp": timestamp
            }
        }

        if self.connection_manager.is_user_online(from_user_id):
            await self.push_message_to_user(from_user_id, reject_notification)
        else:
            await self.offline_store.add_notice(from_user_id, reject_notification)

        return {
            "endpoint": "/friend_request_resp_response",
            "data": {
                "success": True,
                "invitation_id": invitation_id,
                "accepted": False,
                "message": "已拒绝好友申请"
            },
            "code": 200,
            "timestamp": timestamp
        }


@contacts.route("/user/info")
@need_login
async def handle_user_info():
    """
    获取用户基本信息。

    请求 data:
        id: 目标用户 ID

    返回:
        nickname: 昵称
        name:     用户名
        avatar:   头像地址
    """
    self = request.server
    data = request.data

    target_id = data.get("id")
    if not target_id:
        return {
            "endpoint": "/user/info_response",
            "data": {"message": "用户ID (id) 不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    user = await self.user_manager.get_user_by_id(target_id)
    if not user:
        return {
            "endpoint": "/user/info_response",
            "data": {"message": "用户不存在", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    return {
        "endpoint": "/user/info_response",
        "data": {
            "nickname": user.nickname,
            "name": user.username,
            "avatar": user.avatar
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }
