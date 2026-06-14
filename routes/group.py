# routes/group.py — 群组相关路由
import datetime
import uuid
from typing import Optional

from enums import MessageType, GroupRole, GroupStatus
from global_proxy import request
from decorators import need_login
from route_group import RouteGroup

group = RouteGroup("group")


# ========== 辅助函数 ==========

async def _send_group_notification(group_id: str, notification_type: str,
                                   user_id: Optional[int] = None,
                                   operator_id: Optional[int] = None,
                                   **extra_data):
    """发送群通知给所有成员"""
    group_manager = request.server.group_manager
    user_manager = request.server.user_manager

    grp = await group_manager.get_group(group_id)
    if not grp:
        return

    members = await group_manager.get_group_members(group_id)

    notification_data = {
        "type": notification_type,
        "group_id": group_id,
        "group_name": grp.name,
        "timestamp": int(datetime.datetime.now().timestamp()),
        **extra_data
    }

    if user_id:
        user = await user_manager.get_user_by_id(user_id)
        if user:
            notification_data["user_id"] = user_id
            notification_data["user_name"] = user.nickname

    if operator_id:
        operator = await user_manager.get_user_by_id(operator_id)
        if operator:
            notification_data["operator_id"] = operator_id
            notification_data["operator_name"] = operator.nickname

    notification_message = {
        "endpoint": "/group/notification",
        "data": notification_data
    }
    for member in members:
        if request.server.connection_manager.is_user_online(member.user_id):
            await request.server.push_message_to_user(member.user_id, notification_message)


# ========== 群组管理路由 ==========

@group.route("/group/create")
@need_login
async def handle_group_create():
    """创建群组"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_name = data.get("name", "").strip()
    description = data.get("description", "")
    avatar = data.get("avatar", "")
    initial_members = data.get("initial_members", [])

    if not group_name:
        return {
            "endpoint": "/error",
            "data": {"message": "群组名称不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.create_group(
        name=group_name, owner_id=user_id,
        description=description, avatar=avatar
    )

    if not grp:
        return {
            "endpoint": "/error",
            "data": {"message": "创建群组失败", "code": 500},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    added_members = []
    for member_id in initial_members:
        if member_id != user_id:
            if await group_manager.add_member(grp.group_id, member_id, GroupRole.MEMBER):
                added_members.append(member_id)

    return {
        "endpoint": "/group/create_response",
        "data": {
            "success": True,
            "group_id": grp.group_id,
            "group_name": grp.name,
            "description": grp.description,
            "owner_id": grp.owner_id,
            "created_at": grp.created_at,
            "member_count": grp.member_count,
            "initial_members_added": added_members
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/list")
@need_login
async def handle_group_list():
    """获取用户加入的群组列表"""
    user_id = request.server.jwt_manager.get_user_id_from_token(request.request_data["data"]["token"])
    group_manager = request.server.group_manager
    print("user_id:", user_id)
    groups = await group_manager.get_user_groups(user_id)
    print("handle_group_list groups:", groups)
    groups_data = []
    for grp in groups:
        role = await group_manager.get_member_role(grp.group_id, user_id)
        groups_data.append({
            "group_id": grp.group_id,
            "name": grp.name,
            "description": grp.description,
            "avatar": grp.avatar,
            "owner_id": grp.owner_id,
            "member_count": grp.member_count,
            "created_at": grp.created_at,
            "status": grp.status.value,
            "user_role": role.value if role else "none",
            "unread_count": 0,
            "last_message": None
        })

    return {
        "endpoint": "/group/list_response",
        "data": {"groups": groups_data, "count": len(groups_data)},
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/info")
@need_login
async def handle_group_info():
    """获取群组详细信息"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    if not group_id:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.get_group(group_id)

    if not grp:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not await group_manager.is_member(group_id, user_id):
        return {
            "endpoint": "/error",
            "data": {"message": "您不是该群成员", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    members = await group_manager.get_group_members(group_id)

    members_data = []
    for member in members:
        user_info = await request.server.user_manager.get_user_by_id(member.user_id)
        if user_info:
            members_data.append({
                "user_id": member.user_id,
                "username": user_info.username,
                "nickname": user_info.nickname,
                "avatar": user_info.avatar,
                "role": member.role,
                "joined_at": member.joined_at,
                "group_nickname": member.nickname,
                "is_online": request.server.connection_manager.is_user_online(member.user_id)
            })

    user_role = await group_manager.get_member_role(group_id, user_id)

    return {
        "endpoint": "/group/info_response",
        "data": {
            "group_info": {
                "group_id": grp.group_id,
                "name": grp.name,
                "description": grp.description,
                "avatar": grp.avatar,
                "owner_id": grp.owner_id,
                "owner_name": (await request.server.user_manager.get_user_by_id(grp.owner_id)).nickname,
                "member_count": grp.member_count,
                "created_at": grp.created_at,
                "status": grp.status,
                "settings": grp.settings
            },
            "members": members_data,
            "user_role": user_role if user_role else "none",
            "can_invite": (user_role in [GroupRole.OWNER, GroupRole.ADMIN]) or
                          grp.settings.get("invite_permission") == "member"
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/join")
@need_login
async def handle_group_join():
    """加入群组"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    if not group_id:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if await group_manager.is_member(group_id, user_id):
        return {
            "endpoint": "/error",
            "data": {"message": "您已是该群成员", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    success = await group_manager.add_member(group_id, user_id, GroupRole.MEMBER)
    if not success:
        return {
            "endpoint": "/error",
            "data": {"message": "加入群组失败，可能群组已满", "code": 500},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    await _send_group_notification(
        group_id=group_id, notification_type="member_joined",
        user_id=user_id, operator_id=user_id
    )

    return {
        "endpoint": "/group/join_response",
        "data": {"success": True, "group_id": group_id, "group_name": grp.name, "message": "成功加入群组"},
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/invite")
@need_login
async def handle_group_invite():
    """邀请用户加入群组"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    invitee_ids = data.get("invitee_ids", [])

    if not group_id or not invitee_ids:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID和被邀请者ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    user_manager = request.server.user_manager

    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    inviter_role = await group_manager.get_member_role(group_id, user_id)
    invite_permission = grp.settings.get("invite_permission", "admin")

    can_invite = False
    if invite_permission == "all":
        can_invite = True
    elif invite_permission == "member" and inviter_role:
        can_invite = True
    elif invite_permission == "admin" and inviter_role in [GroupRole.ADMIN, GroupRole.OWNER]:
        can_invite = True
    elif invite_permission == "owner" and inviter_role == GroupRole.OWNER:
        can_invite = True

    if not can_invite:
        return {
            "endpoint": "/error",
            "data": {"message": "您没有邀请权限", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    success_invites = []
    failed_invites = []

    for invitee_id in invitee_ids:
        invitee = await user_manager.get_user_by_id(invitee_id)
        if not invitee:
            failed_invites.append({"user_id": invitee_id, "reason": "用户不存在"})
            continue

        if await group_manager.is_member(group_id, invitee_id):
            failed_invites.append({"user_id": invitee_id, "reason": "已是群成员"})
            continue

        invitation_message = {
            "endpoint": "/group/invitation_received",
            "data": {
                "invitation_id": f"inv_{uuid.uuid4().hex[:8]}",
                "group_id": group_id,
                "group_name": grp.name,
                "group_description": grp.description,
                "inviter_id": user_id,
                "inviter_name": (await user_manager.get_user_by_id(user_id)).nickname,
                "created_at": int(datetime.datetime.now().timestamp())
            }
        }

        if request.server.connection_manager.is_user_online(invitee_id):
            await request.server.push_message_to_user(invitee_id, invitation_message)
            success_invites.append(invitee_id)
        else:
            await request.server.offline_store.add_notice(invitee_id, invitation_message)
            success_invites.append(invitee_id)

    return {
        "endpoint": "/group/invite_response",
        "data": {
            "success": True, "group_id": group_id,
            "inviter_id": user_id,
            "success_invites": success_invites,
            "failed_invites": failed_invites,
            "total_invited": len(invitee_ids)
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/leave")
@need_login
async def handle_group_leave():
    """退出群组"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    if not group_id:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not await group_manager.is_member(group_id, user_id):
        return {
            "endpoint": "/error",
            "data": {"message": "您不是该群成员", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if user_id == grp.owner_id:
        return {
            "endpoint": "/error",
            "data": {"message": "群主不能直接退出，请先转移群主或解散群", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    success = await group_manager.remove_member(group_id, user_id)
    if not success:
        return {
            "endpoint": "/error",
            "data": {"message": "退出群组失败", "code": 500},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    await _send_group_notification(
        group_id=group_id, notification_type="member_left",
        user_id=user_id, operator_id=user_id
    )

    return {
        "endpoint": "/group/leave_response",
        "data": {"success": True, "group_id": group_id, "message": "已成功退出群组"},
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/kick")
@need_login
async def handle_group_kick():
    """踢出群成员"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    target_user_id = data.get("target_user_id")
    reason = data.get("reason", "")

    if not group_id or not target_user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID和目标用户ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    operator_role = await group_manager.get_member_role(group_id, user_id)
    if operator_role not in [GroupRole.OWNER, GroupRole.ADMIN]:
        return {
            "endpoint": "/error",
            "data": {"message": "您没有踢人权限", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not await group_manager.is_member(group_id, target_user_id):
        return {
            "endpoint": "/error",
            "data": {"message": "目标用户不是群成员", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if target_user_id == user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "不能踢出自己", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    target_role = await group_manager.get_member_role(group_id, target_user_id)
    if target_role == GroupRole.OWNER:
        return {
            "endpoint": "/error",
            "data": {"message": "不能踢出群主", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if target_role == GroupRole.ADMIN and operator_role != GroupRole.OWNER:
        return {
            "endpoint": "/error",
            "data": {"message": "只有群主可以踢出管理员", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    success = await group_manager.remove_member(group_id, target_user_id)
    if not success:
        return {
            "endpoint": "/error",
            "data": {"message": "踢出成员失败", "code": 500},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    await _send_group_notification(
        group_id=group_id, notification_type="member_kicked",
        user_id=target_user_id, operator_id=user_id, reason=reason
    )

    return {
        "endpoint": "/group/kick_response",
        "data": {"success": True, "group_id": group_id, "target_user_id": target_user_id, "message": "已成功踢出成员"},
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/ban")
@need_login
async def handle_group_ban():
    """管理员禁言群成员"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    target_user_id = data.get("target_user_id")
    ban_time = data.get("time")

    if not group_id or not target_user_id or ban_time is None:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID、目标用户ID和禁言时间不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    operator_role = await group_manager.get_member_role(group_id, user_id)
    if operator_role not in [GroupRole.OWNER, GroupRole.ADMIN]:
        return {
            "endpoint": "/error",
            "data": {"message": "您没有禁言权限", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not await group_manager.is_member(group_id, target_user_id):
        return {
            "endpoint": "/error",
            "data": {"message": "目标用户不是群成员", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if target_user_id == user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "不能禁言自己", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    target_role = await group_manager.get_member_role(group_id, target_user_id)
    if target_role == GroupRole.OWNER:
        return {
            "endpoint": "/error",
            "data": {"message": "不能禁言群主", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if target_role == GroupRole.ADMIN and operator_role != GroupRole.OWNER:
        return {
            "endpoint": "/error",
            "data": {"message": "只有群主可以禁言管理员", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if str(ban_time).lower() == "forever":
        duration_minutes = 52560000
        ban_display = "永久"
    else:
        try:
            seconds = int(ban_time)
            if seconds <= 0:
                duration_minutes = 0
                ban_display = "解除禁言"
            else:
                duration_minutes = max(1, seconds // 60)
                ban_display = f"{seconds}秒"
        except (ValueError, TypeError):
            return {
                "endpoint": "/error",
                "data": {"message": "禁言时间无效，请输入秒数或'forever'", "code": 400},
                "timestamp": int(datetime.datetime.now().timestamp())
            }

    success = await group_manager.mute_member(group_id, target_user_id, duration_minutes)
    if not success:
        return {
            "endpoint": "/error",
            "data": {"message": "禁言失败", "code": 500},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    return {
        "endpoint": "/group/ban_response",
        "data": {
            "success": True, "group_id": group_id,
            "target_user_id": target_user_id,
            "duration": ban_display,
            "message": f"已禁言{ban_display}" if duration_minutes > 0 else "已解除禁言"
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@group.route("/group/settings/update")
@need_login
async def handle_group_settings_update():
    """更新群组设置"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    settings = data.get("settings", {})

    if not group_id or not settings:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID和设置不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    operator_role = await group_manager.get_member_role(group_id, user_id)
    if operator_role not in [GroupRole.OWNER, GroupRole.ADMIN]:
        return {
            "endpoint": "/error",
            "data": {"message": "您没有修改设置的权限", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    restricted_settings = ["invite_permission", "message_permission"]
    if operator_role != GroupRole.OWNER:
        for key in restricted_settings:
            if key in settings:
                return {
                    "endpoint": "/error",
                    "data": {"message": f"只有群主可以修改 {key} 设置", "code": 403},
                    "timestamp": int(datetime.datetime.now().timestamp())
                }

    success = await group_manager.update_group_settings(group_id, settings)
    if not success:
        return {
            "endpoint": "/error",
            "data": {"message": "更新设置失败", "code": 500},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    await _send_group_notification(
        group_id=group_id, notification_type="settings_updated",
        operator_id=user_id, settings_changed=list(settings.keys())
    )

    return {
        "endpoint": "/group/settings/update_response",
        "data": {"success": True, "group_id": group_id, "updated_settings": settings, "message": "群组设置已更新"},
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


# ========== 群消息路由 ==========

@group.route("/group/message/send")
@need_login
async def handle_group_message_send():
    """发送群消息"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    message_type = data.get("type", MessageType.TEXT.value)
    content = data.get("content", {})
    client_msg_id = data.get("client_msg_id")
    at_users = data.get("at_users", [])
    at_all = data.get("at_all", False)

    if not group_id:
        return {
            "endpoint": "/group/message/send_response",
            "data": {"message": "群组ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not content:
        return {
            "endpoint": "/group/message/send_response",
            "data": {"message": "消息内容不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    user_manager = request.server.user_manager

    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/group/message/send_response",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not await group_manager.is_member(group_id, user_id):
        return {
            "endpoint": "/group/message/send_response",
            "data": {"message": "您不是该群成员", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if await group_manager.is_muted(group_id, user_id):
        return {
            "endpoint": "/group/message/send_response",
            "data": {"message": "您已被禁言，不能发送消息", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    user_role = await group_manager.get_member_role(group_id, user_id)
    message_permission = grp.settings.get("message_permission", "all")

    can_send = False
    if message_permission == "all":
        can_send = True
    elif message_permission == "member_only" and user_role:
        can_send = True
    elif message_permission == "admin_only" and user_role in [GroupRole.ADMIN, GroupRole.OWNER]:
        can_send = True

    if not can_send:
        return {
            "endpoint": "/group/message/send_response",
            "data": {"message": "您没有发言权限", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    message_id = str(uuid.uuid4())
    timestamp = int(datetime.datetime.now().timestamp())

    sender = await user_manager.get_user_by_id(user_id)

    group_message = {
        "endpoint": "/group/message/receive",
        "data": {
            "message_id": message_id,
            "group_id": group_id,
            "group_name": grp.name,
            "sender_id": user_id,
            "sender_info": {
                "user_id": user_id,
                "username": sender.username,
                "nickname": sender.nickname,
                "avatar": sender.avatar,
                "group_role": user_role.value if user_role else "member"
            },
            "type": message_type,
            "content": content,
            "timestamp": timestamp,
            "client_msg_id": client_msg_id,
            "at_users": at_users,
            "at_all": at_all,
            "is_system": False
        }
    }
    await request.server.message_manager.save_group_message(group_message)

    members = await group_manager.get_group_members(group_id)

    delivered_to = []
    offline_members = []

    for member in members:
        if member.user_id == user_id:
            continue

        if request.server.connection_manager.is_user_online(member.user_id):
            await request.server.push_message_to_user(member.user_id, group_message)
            delivered_to.append(member.user_id)
        else:
            await request.server.offline_store.add_offline_message(member.user_id, group_message)
            offline_members.append(member.user_id)

    return {
        "endpoint": "/group/message/send_response",
        "data": {
            "success": True,
            "message_id": message_id,
            "group_id": group_id,
            "client_msg_id": client_msg_id,
            "timestamp": timestamp,
            "delivered_to": delivered_to,
            "offline_members": offline_members,
            "total_members": len(members) - 1
        },
        "code": 200,
        "timestamp": timestamp
    }


@group.route("/group/messages/history")
@need_login
async def handle_group_messages_history():
    """获取群聊历史消息"""
    data = request.data
    user_id = request.user_id

    if not user_id:
        return {
            "endpoint": "/error",
            "data": {"message": "用户未登录", "code": 401},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_id = data.get("group_id")
    limit = data.get("limit", 50)
    last_msg_id = data.get("last_msg_id")

    if not group_id:
        return {
            "endpoint": "/error",
            "data": {"message": "群组ID不能为空", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    group_manager = request.server.group_manager
    grp = await group_manager.get_group(group_id)
    if not grp or grp.status != GroupStatus.ACTIVE:
        return {
            "endpoint": "/error",
            "data": {"message": "群组不存在或已解散", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    if not await group_manager.is_member(group_id, user_id):
        return {
            "endpoint": "/error",
            "data": {"message": "您不是该群成员", "code": 403},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    messages = await request.server.message_manager.get_group_messages(
        group_id=group_id, limit=limit, last_msg_id=last_msg_id
    )

    return {
        "endpoint": "/group/messages/history_response",
        "data": {
            "group_id": group_id,
            "messages": messages,
            "has_more": False,
            "last_msg_id": last_msg_id,
            "count": len(messages)
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }
