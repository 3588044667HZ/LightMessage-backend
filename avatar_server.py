import asyncio
import logging
import os
import uuid
from typing import Optional

import aiohttp
from aiohttp import web
import aiohttp_cors

import config

AVATAR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatars")
GROUP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "groups")
MAX_FILE_SIZE = 2 * 1024 * 1024  # 2MB
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

# 主服务器鉴权接口地址
AUTH_VERIFY_URL = "http://127.0.0.1:8766/auth/verify_http"

logger = logging.getLogger("AvatarServer")


async def verify_token(token: str) -> Optional[dict]:
    """调用主服务器鉴权接口验证 token"""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                AUTH_VERIFY_URL,
                json={"token": token},
                timeout=aiohttp.ClientTimeout(total=5)
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("valid"):
                        return data.get("payload")
                return None
    except Exception as e:
        logger.error(f"鉴权请求失败: {e}")
        return None


def get_extension(filename: str) -> str:
    """从文件名提取扩展名"""
    _, ext = os.path.splitext(filename)
    return ext.lower()


async def handle_upload_avatar(request: web.Request) -> web.Response:
    """头像上传接口，需要 token 鉴权"""
    # 从 header 或 query 获取 token
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        token = request.query.get("token", "")

    if not token:
        return web.json_response({"error": "缺少token"}, status=401)

    # 验证 token
    payload = await verify_token(token)
    if not payload:
        return web.json_response({"error": "token无效或已过期"}, status=401)

    user_id = payload.get("user_id")
    if not user_id:
        return web.json_response({"error": "token中缺少user_id"}, status=401)

    # 读取上传文件
    reader = await request.multipart()
    field = await reader.next()
    if not field or field.name != "avatar":
        return web.json_response({"error": "缺少avatar文件字段"}, status=400)

    filename = field.filename or ""
    ext = get_extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        return web.json_response(
            {"error": f"不支持的文件格式，允许: {', '.join(ALLOWED_EXTENSIONS)}"},
            status=400
        )

    # 限制文件大小
    size = 0
    chunks = []
    while True:
        chunk = await field.read_chunk(8192)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_FILE_SIZE:
            return web.json_response(
                {"error": f"文件大小超过限制({MAX_FILE_SIZE // 1024 // 1024}MB)"},
                status=400
            )
        chunks.append(chunk)

    # 保存文件
    save_filename = f"{user_id}{ext}"
    save_path = os.path.join(AVATAR_DIR, save_filename)

    os.makedirs(AVATAR_DIR, exist_ok=True)
    with open(save_path, "wb") as f:
        for chunk in chunks:
            f.write(chunk)

    avatar_url = f"{config.base_url}/avatar/{user_id}"

    logger.info(f"用户 {user_id} 上传头像成功: {save_filename}")
    return web.json_response({
        "success": True,
        "user_id": user_id,
        "avatar_url": avatar_url,
        "filename": save_filename
    })


async def handle_upload_group_avatar(request: web.Request) -> web.Response:
    """群头像上传接口，需要 token 鉴权"""
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        token = request.query.get("token", "")

    if not token:
        return web.json_response({"error": "缺少token"}, status=401)

    payload = await verify_token(token)
    if not payload:
        return web.json_response({"error": "token无效或已过期"}, status=401)

    group_id = request.match_info.get("group_id", "")
    if not group_id:
        return web.json_response({"error": "缺少group_id"}, status=400)

    reader = await request.multipart()
    field = await reader.next()
    if not field or field.name != "avatar":
        return web.json_response({"error": "缺少avatar文件字段"}, status=400)

    filename = field.filename or ""
    ext = get_extension(filename)
    if ext not in ALLOWED_EXTENSIONS:
        return web.json_response(
            {"error": f"不支持的文件格式，允许: {', '.join(ALLOWED_EXTENSIONS)}"},
            status=400
        )

    size = 0
    chunks = []
    while True:
        chunk = await field.read_chunk(8192)
        if not chunk:
            break
        size += len(chunk)
        if size > MAX_FILE_SIZE:
            return web.json_response(
                {"error": f"文件大小超过限制({MAX_FILE_SIZE // 1024 // 1024}MB)"},
                status=400
            )
        chunks.append(chunk)

    save_filename = f"{group_id}{ext}"
    save_path = os.path.join(GROUP_DIR, save_filename)

    os.makedirs(GROUP_DIR, exist_ok=True)
    with open(save_path, "wb") as f:
        for chunk in chunks:
            f.write(chunk)

    avatar_url = f"{config.base_url}/group/{group_id}"

    logger.info(f"群组 {group_id} 上传头像成功: {save_filename}")
    return web.json_response({
        "success": True,
        "group_id": group_id,
        "avatar_url": avatar_url,
        "filename": save_filename
    })


async def handle_get_avatar(request: web.Request) -> web.Response:
    """获取用户头像（无需鉴权，公开访问）"""
    uid = request.match_info.get("uid", "")

    # 尝试多种扩展名
    for ext in ALLOWED_EXTENSIONS:
        filepath = os.path.join(AVATAR_DIR, f"{uid}{ext}")
        if os.path.exists(filepath):
            return web.FileResponse(filepath)

    # 尝试默认头像
    default_path = os.path.join(AVATAR_DIR, "default.jpg")
    if os.path.exists(default_path):
        return web.FileResponse(default_path)

    return web.json_response({"error": "头像不存在"}, status=404)


async def handle_get_group_avatar(request: web.Request) -> web.Response:
    """获取群头像（无需鉴权，公开访问）"""
    group_id = request.match_info.get("group_id", "")

    for ext in ALLOWED_EXTENSIONS:
        filepath = os.path.join(GROUP_DIR, f"{group_id}{ext}")
        if os.path.exists(filepath):
            return web.FileResponse(filepath)

    default_path = os.path.join(GROUP_DIR, "group_default.jpg")
    if os.path.exists(default_path):
        return web.FileResponse(default_path)

    return web.json_response({"error": "群头像不存在"}, status=404)


def create_app() -> web.Application:
    """创建 aiohttp 应用"""
    app = web.Application()

    # CORS 配置，允许前端跨域上传
    cors = aiohttp_cors.setup(app, defaults={
        "*": aiohttp_cors.ResourceOptions(
            allow_credentials=True,
            expose_headers=["*"],
            allow_headers=["*"],
            allow_methods=["*"]
        )
    })

    # 注册路由
    upload_route = app.router.add_post("/avatar/upload", handle_upload_avatar)
    group_upload_route = app.router.add_post("/group/{group_id}/upload", handle_upload_group_avatar)
    get_route = app.router.add_get("/avatar/{uid}", handle_get_avatar)
    group_get_route = app.router.add_get("/group/{group_id}", handle_get_group_avatar)

    cors.add(upload_route)
    cors.add(group_upload_route)
    cors.add(get_route)
    cors.add(group_get_route)

    return app


async def start_avatar_server():
    """启动头像服务器"""
    app = create_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8080)
    await site.start()
    logger.info("头像服务器启动: http://0.0.0.0:8080")
    return runner


async def stop_avatar_server(runner: web.AppRunner):
    """停止头像服务器"""
    await runner.cleanup()
    logger.info("头像服务器已停止")
