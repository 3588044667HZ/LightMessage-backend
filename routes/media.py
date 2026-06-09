# routes/media.py — 媒体/图片相关路由
import base64
import datetime
from typing import Optional

from global_proxy import request
from decorators import need_login
from route_group import RouteGroup

media = RouteGroup("media")

# 图片大小限制：10MB
MAX_PIC_SIZE = 10 * 1024 * 1024


@media.route("/upload_pic")
@need_login
async def handle_upload_pic():
    """
    上传图片。

    请求 data:
        data:       base64 编码的图片二进制数据
        content_type: MIME 类型（可选，默认 image/png）

    返回:
        pic_id: 图片唯一标识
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

    b64_data = data.get("data")
    if not b64_data:
        return {
            "endpoint": "/error",
            "data": {"message": "缺少图片数据 (data)", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    content_type = data.get("content_type", "image/png")

    # 解码 base64
    try:
        binary_data = base64.b64decode(b64_data)
    except Exception:
        return {
            "endpoint": "/error",
            "data": {"message": "图片数据 base64 解码失败", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    # 检查大小
    if len(binary_data) > MAX_PIC_SIZE:
        return {
            "endpoint": "/error",
            "data": {"message": f"图片大小超过限制 ({MAX_PIC_SIZE // 1024 // 1024}MB)", "code": 413},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    pic_id = await self.object_store.store(binary_data, content_type)
    if not pic_id:
        return {
            "endpoint": "/error",
            "data": {"message": "图片存储失败", "code": 500},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    return {
        "endpoint": "/upload_pic_response",
        "data": {
            "pic_id": pic_id,
            "size": len(binary_data),
            "content_type": content_type,
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }


@media.route("/get_pic")
async def handle_get_pic():
    """
    通过 pic_id 获取图片。

    请求 data:
        pic_id: 图片唯一标识

    返回:
        data:         base64 编码的图片二进制数据
        content_type: MIME 类型
        pic_id:       图片 ID
    """
    self = request.server
    data = request.data

    pic_id = data.get("pic_id")
    if not pic_id:
        return {
            "endpoint": "/error",
            "data": {"message": "缺少 pic_id", "code": 400},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    result = await self.object_store.retrieve(pic_id)
    if not result:
        return {
            "endpoint": "/error",
            "data": {"message": "图片不存在", "code": 404},
            "timestamp": int(datetime.datetime.now().timestamp())
        }

    binary_data, content_type = result

    return {
        "endpoint": "/get_pic_response",
        "data": {
            "pic_id": pic_id,
            "data": base64.b64encode(binary_data).decode("ascii"),
            "content_type": content_type,
            "size": len(binary_data),
        },
        "code": 200,
        "timestamp": int(datetime.datetime.now().timestamp())
    }
