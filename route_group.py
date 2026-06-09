# route_group.py — 类 Flask Blueprint 的路由分组机制
#
# 使用方式：
#   from route_group import RouteGroup
#
#   auth = RouteGroup("auth")
#
#   @auth.route("/auth/login")
#   async def handle_login():
#       ...
#
# 然后在 router.py 中统一注册：
#   from routes.auth import auth
#   from routes.contacts import contacts
#   server.register_group(auth)
#   server.register_group(contacts)
from typing import Callable


class RouteGroup:
    """
    路由分组，类似 Flask 的 Blueprint。

    允许路由模块在不依赖服务器实例的情况下声明路由，
    由主程序统一将 RouteGroup 注册到服务器。
    """

    def __init__(self, name: str):
        self.name = name
        self._deferred_routes: list[tuple[str, Callable]] = []

    def route(self, endpoint: str):
        """注册路由的装饰器（用法与 server.route 一致）"""

        def decorator(func):
            self._deferred_routes.append((endpoint, func))
            return func

        return decorator

    def register(self, server):
        """将本组所有路由注册到 WebSocket 服务器"""
        for endpoint, handler in self._deferred_routes:
            server.handlers[endpoint] = handler
