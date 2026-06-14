import hashlib
import logging
from typing import Dict, Optional, List

from models import User
from pymongo import AsyncMongoClient
import config

uri = config.mongo_uri


class UserManager:
    """用户管理"""

    def __init__(self):
        self.logger = logging.getLogger("UserManager")
        self.username_to_id: Dict[str, int] = {}
        self.dbclient = AsyncMongoClient(uri)
        self.db = self.dbclient["IM"]["user"]

    async def initialize(self):
        """初始化：创建索引和示例用户"""
        await self._create_indexes()
        await self._initialize_sample_users()

    async def _create_indexes(self):
        """创建数据库索引"""
        try:
            await self.db.create_index("user_id", unique=True)
            await self.db.create_index("username")
            self.logger.info("用户管理器索引创建完成")
        except Exception as e:
            self.logger.error(f"创建索引失败: {e}")

    async def _initialize_sample_users(self):
        """初始化示例用户"""
        # 检查是否已有用户
        count = await self.db.count_documents({})
        if count > 0:
            return

        sample_users = [
            {
                "user_id": 1,
                "username": "lwr",
                "nickname": "LWR",
                "password": "NieQie123",
                "department": "技术部",
                "tags": ["后端开发", "Python"],
                "avatar": f"{config.base_url}/avatar/1",
                "contacts": [2]
            },
            {
                "user_id": 2,
                "username": "zls",
                "nickname": "ZLS",
                "password": "YiQi123",
                "department": "设计部",
                "tags": ["UI设计", "产品"],
                "avatar": f"{config.base_url}/avatar/2",
                "contacts": [1]
            },
            {
                "user_id": 3,
                "username": "test",
                "nickname": "测试用户",
                "password": "test123",
                "department": "测试部",
                "tags": ["测试", "QA"],
                "contacts": [1, 2],
                "avatar": f"{config.base_url}/avatar/3"
            }
        ]

        for user_data in sample_users:
            await self.db.insert_one({
                "user_id": user_data["user_id"],
                "username": user_data["username"],
                "nickname": user_data["nickname"],
                "password": user_data["password"],
                "department": user_data["department"],
                "tags": user_data["tags"],
                "avatar": user_data["avatar"],
                "contacts": user_data["contacts"]
            })
            self.username_to_id[user_data["username"]] = user_data["user_id"]

        self.logger.info("示例用户初始化完成")

    @staticmethod
    def hash_password(password: str, salt: str) -> str:
        """密码哈希（生产环境应该用bcrypt）"""
        # 这里使用简单的SHA256，生产环境请用bcrypt或argon2
        return hashlib.sha256((password + salt).encode()).hexdigest()

    async def verify_password(self, user_id: int, password: str) -> bool:
        """验证密码"""
        res = await self.db.find_one({"user_id": user_id})
        if not res:
            return False

        stored_hash = self.hash_password(res["password"], str(user_id))
        password_hash = self.hash_password(password, str(user_id))
        return password_hash == stored_hash

    async def get_user_by_username(self, username: str) -> Optional[User]:
        """根据用户名获取用户"""
        doc = await self.db.find_one({"username": username})
        if doc:
            return await self.get_user_by_id(doc["user_id"])
        return None

    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        """根据ID获取用户"""
        res = await self.db.find_one({"user_id": user_id})
        if not res:
            return None
        return User(user_id=user_id, username=res.get("username", ""), nickname=res["nickname"],
                    password_hash=self.hash_password(res["password"], str(user_id)), avatar=res["avatar"],
                    department=res["department"], tags=res["tags"], contact_list=res["contacts"])

    async def get_user_contacts(self, user_id: int) -> List[User]:
        """获取用户的联系人列表"""
        user = await self.get_user_by_id(user_id)
        if not user:
            return []

        contacts = []
        for contact_id in user.contact_list:
            contact = await self.get_user_by_id(contact_id)
            if contact:
                contacts.append(contact)

        return contacts

    async def search_users(self, keyword: str, limit: int = 20) -> List[User]:
        """搜索用户"""
        try:
            query = {
                "$or": [
                    {"username": {"$regex": keyword, "$options": "i"}},
                    {"nickname": {"$regex": keyword, "$options": "i"}},
                    {"department": {"$regex": keyword, "$options": "i"}}
                ]
            }
            cursor = self.db.find(query).limit(limit)
            users_data = await cursor.to_list(length=limit)

            results = []
            for res in users_data:
                results.append(User(
                    user_id=res["user_id"],
                    username=res.get("username", ""),
                    nickname=res["nickname"],
                    password_hash=self.hash_password(res["password"], str(res["user_id"])),
                    avatar=res.get("avatar", "default.jpg"),
                    department=res.get("department", ""),
                    tags=res.get("tags", []),
                    contact_list=res.get("contacts", [])
                ))
            return results
        except Exception as e:
            print(f"搜索用户失败: {e}")
            return []

    async def add_contact(self, user_id: int, contact_id: int) -> bool:
        """
        添加联系人（持久化到 MongoDB）。
        如果已经是联系人则跳过。
        """
        try:
            result = await self.db.update_one(
                {"user_id": user_id},
                {"$addToSet": {"contacts": contact_id}}
            )
            return result.matched_count > 0
        except Exception as e:
            self.logger.error(f"添加联系人失败: user={user_id}, contact={contact_id}, error={e}")
            return False
