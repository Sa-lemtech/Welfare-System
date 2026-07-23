import json
import logging
from typing import Dict, Any, Optional
import redis.asyncio as redis
from app.core.config import settings

logger = logging.getLogger(__name__)

class SessionManager:
    """
    Session context manager storing session state, active entities,
    and windowed conversation logs in Redis with in-memory fallback.
    """

    _redis_client: Optional[redis.Redis] = None
    _in_memory_store: Dict[str, Dict[str, Any]] = {}

    @classmethod
    async def get_redis(cls) -> Optional[redis.Redis]:
        if cls._redis_client is None:
            redis_url = getattr(settings, "REDIS_URL", "redis://localhost:6379/0")
            try:
                client = redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1)
                await client.ping()
                cls._redis_client = client
                logger.info("Connected to Redis session store.")
            except Exception as e:
                logger.warning(f"Redis unavailable, using in-memory session fallback: {e}")
                cls._redis_client = None
        return cls._redis_client

    @classmethod
    async def get_session(cls, session_id: str) -> Dict[str, Any]:
        client = await cls.get_redis()
        if client:
            try:
                data = await client.get(f"session:{session_id}")
                if data:
                    return json.loads(data)
            except Exception as e:
                logger.error(f"Error reading session from Redis: {e}")

        return cls._in_memory_store.get(session_id, {})

    @classmethod
    async def save_session(cls, session_id: str, data: Dict[str, Any], ttl_seconds: int = 3600) -> None:
        client = await cls.get_redis()
        if client:
            try:
                await client.setex(f"session:{session_id}", ttl_seconds, json.dumps(data, default=str))
                return
            except Exception as e:
                logger.error(f"Error saving session to Redis: {e}")

        cls._in_memory_store[session_id] = data

    @classmethod
    async def update_context_window(cls, session_id: str, role: str, content: str) -> Dict[str, Any]:
        session = await cls.get_session(session_id)
        history = session.get("history", [])
        history.append({"role": role, "content": content})
        # Keep last 10 dialog turns
        session["history"] = history[-10:]
        await cls.save_session(session_id, session)
        return session
