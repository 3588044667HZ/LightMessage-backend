# routes/contacts.py — 联系人相关路由
import datetime
from typing import Optional

from enums import UserStatus
from global_proxy import request
from decorators import need_login
from route_group import RouteGroup

contacts = RouteGroup("contacts")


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

    if target_user_id not in user.contact_list:
        user.contact_list.append(target_user_id)

    if user_id not in target_user.contact_list:
        target_user.contact_list.append(user_id)

    response = {
        "endpoint": "/contacts/add_response",
        "data": {"success": True, "user_id": target_user_id, "nickname": target_user.nickname},
        "code": 200
    }

    if request_id:
        response["request_id"] = request_id

    await self.send_message(connection.websocket, response)
