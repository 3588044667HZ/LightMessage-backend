# router.py — WebSocket 服务器实例创建与路由注册入口
from IMWebSocketServer import IMWebSocketServer
from routes import all_groups

server = IMWebSocketServer(
    host="0.0.0.0",
    port=8765,
    heartbeat_timeout=60,  # 60秒心跳超时
    heartbeat_interval=30  # 30秒检查一次
)

# 注册所有路由组（类 Flask Blueprint）
for _group in all_groups:
    server.register_group(_group)
