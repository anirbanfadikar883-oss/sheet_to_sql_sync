import logging
import redis.asyncio as aioredis
from src.config import settings

logger = logging.getLogger("deltasync.cache")

class CacheManager:
    def __init__(self):
        self.redis = None

    async def connect(self):
        if not self.redis:
            logger.info("Connecting to Redis cache pool...")
            self.redis = aioredis.Redis(
                host=settings.REDIS_HOST,
                port=settings.REDIS_PORT,
                decode_responses=True
            )

    async def disconnect(self):
        if self.redis:
            logger.info("Closing Redis cache connection...")
            await self.redis.aclose()
            self.redis = None

    async def acquire_lock(self, lock_name: str, timeout: int = 60) -> bool:
        """
        Acquire a distributed lock using Redis SETNX with expiration (TTL).
        Returns True if acquired successfully, False otherwise.
        """
        lock_key = f"deltasync:lock:{lock_name}"
        # set with nx=True is SETNX, ex specifies expiration in seconds
        success = await self.redis.set(lock_key, "locked", nx=True, ex=timeout)
        if success:
            logger.debug(f"Distributed lock '{lock_name}' acquired (TTL: {timeout}s).")
            return True
        logger.warning(f"Failed to acquire lock '{lock_name}' - execution already in progress.")
        return False

    async def release_lock(self, lock_name: str):
        """Release distributed lock."""
        lock_key = f"deltasync:lock:{lock_name}"
        await self.redis.delete(lock_key)
        logger.debug(f"Distributed lock '{lock_name}' released.")

    def _get_hash_key(self, candidate_id: str) -> str:
        return f"deltasync:hash:{candidate_id}"

    async def get_row_hashes(self, candidate_ids: list[str]) -> list[str | None]:
        """Bulk fetch hashes for a list of candidate_ids."""
        if not candidate_ids:
            return []
        keys = [self._get_hash_key(cid) for cid in candidate_ids]
        return await self.redis.mget(keys)

    async def set_row_hashes(self, hash_mapping: dict[str, str]):
        """Bulk set hashes in Redis."""
        if not hash_mapping:
            return
        # Map prefixed key to its MD5 hash
        prefixed_mapping = {self._get_hash_key(cid): h for cid, h in hash_mapping.items()}
        await self.redis.mset(prefixed_mapping)

cache = CacheManager()
