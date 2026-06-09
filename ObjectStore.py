# ObjectStore.py — 二进制对象存储（图片等）
import uuid
import datetime
import logging
from typing import Optional, Tuple

from bson import Binary
from pymongo import AsyncMongoClient

import config

uri = config.mongo_uri


class ObjectStore:
    """
    基于 MongoDB 的二进制对象存储。
    使用 pic_id (UUID) 作为键，存储二进制内容及 content_type。
    支持最大 16MB 的单文件（BSON 文档大小限制）。
    """

    def __init__(self):
        self.logger = logging.getLogger("ObjectStore")
        self.dbclient = AsyncMongoClient(uri)
        self.db_objects = self.dbclient["IM"]["objects"]

    async def initialize(self):
        """创建索引"""
        try:
            await self.db_objects.create_index("pic_id", unique=True)
            await self.db_objects.create_index("created_at")
            self.logger.debug("对象存储索引创建完成")
        except Exception as e:
            self.logger.error(f"创建对象存储索引失败: {e}")

    async def store(self, data: bytes, content_type: str = "image/png") -> str:
        """
        存储二进制对象。

        Args:
            data: 二进制数据
            content_type: MIME 类型

        Returns:
            pic_id (UUID 字符串)；失败时返回空字符串
        """
        try:
            pic_id = str(uuid.uuid4())
            record = {
                "pic_id": pic_id,
                "data": Binary(data),
                "content_type": content_type,
                "size": len(data),
                "created_at": datetime.datetime.now(),
            }
            await self.db_objects.insert_one(record)
            self.logger.debug(f"存储对象: {pic_id}, 大小: {len(data)} bytes, 类型: {content_type}")
            return pic_id
        except Exception as e:
            self.logger.error(f"存储对象失败: {e}")
            return ""

    async def retrieve(self, pic_id: str) -> Optional[Tuple[bytes, str]]:
        """
        通过 pic_id 获取对象。

        Returns:
            (data: bytes, content_type: str) 或 None
        """
        try:
            doc = await self.db_objects.find_one({"pic_id": pic_id})
            if not doc:
                return None
            return bytes(doc["data"]), doc["content_type"]
        except Exception as e:
            self.logger.error(f"获取对象失败: {pic_id}, 错误: {e}")
            return None

    async def delete(self, pic_id: str) -> bool:
        """删除对象"""
        try:
            result = await self.db_objects.delete_one({"pic_id": pic_id})
            return result.deleted_count > 0
        except Exception as e:
            self.logger.error(f"删除对象失败: {pic_id}, 错误: {e}")
            return False
