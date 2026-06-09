import logging
from aiohttp import web
import aiohttp_cors

logger = logging.getLogger("AuthHTTPServer")


def create_auth_app(jwt_manager):
    """创建鉴权 HTTP 应用"""
    app = web.Application()

    async def handle_verify_http(request: web.Request) -> web.Response:
        """HTTP 鉴权接口 - 供头像服务器等第三方服务调用"""
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"valid": False, "error": "无效的请求体"}, status=400)

        token = data.get("token", "")
        if not token:
            return web.json_response({"valid": False, "error": "缺少token"}, status=400)

        payload = jwt_manager.verify_token(token)
        if payload:
            return web.json_response({
                "valid": True,
                "payload": {
                    "user_id": payload.get("user_id"),
                    "username": payload.get("username")
                }
            })
        else:
            return web.json_response({"valid": False, "error": "token无效或已过期"}, status=401)

    async def handle_ping(request: web.Request) -> web.Response:
        """健康检查"""
        return web.json_response({"status": "ok"})

    # CORS 配置，允许头像服务器跨域调用
    cors = aiohttp_cors.setup(app, defaults={
        "*": aiohttp_cors.ResourceOptions(
            allow_credentials=True,
            expose_headers=["*"],
            allow_headers=["*"],
            allow_methods=["*"]
        )
    })

    verify_route = app.router.add_post("/auth/verify_http", handle_verify_http)
    ping_route = app.router.add_get("/ping", handle_ping)

    cors.add(verify_route)
    cors.add(ping_route)

    return app


async def start_auth_http_server(jwt_manager, port=8766):
    """启动鉴权 HTTP 服务"""
    app = create_auth_app(jwt_manager)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"鉴权 HTTP 服务启动: http://0.0.0.0:{port}")
    return runner


async def stop_auth_http_server(runner: web.AppRunner):
    """停止鉴权 HTTP 服务"""
    await runner.cleanup()
    logger.info("鉴权 HTTP 服务已停止")