import asyncio
import logging

from router import server
from auth_http_server import start_auth_http_server, stop_auth_http_server
from avatar_server import start_avatar_server, stop_avatar_server

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 各服务 runner 引用
auth_runner = None
avatar_runner = None


async def main():
    """主函数 - 启动所有服务"""
    global auth_runner, avatar_runner

    try:
        # 1. 初始化主 WebSocket 服务器
        await server.initialize()

        # 2. 启动鉴权 HTTP 服务（供头像服务器等调用）
        auth_runner = await start_auth_http_server(server.jwt_manager, port=8766)

        # 3. 启动头像服务器
        avatar_runner = await start_avatar_server()

        # 4. 启动主 WebSocket 服务器（阻塞式，永久运行）
        await server.start()
    except KeyboardInterrupt:
        logger.info("接收到中断信号，正在关闭所有服务...")
    finally:
        # 按顺序停止各服务
        await server.stop()
        if avatar_runner:
            await stop_avatar_server(avatar_runner)
        if auth_runner:
            await stop_auth_http_server(auth_runner)


if __name__ == "__main__":
    asyncio.run(main())