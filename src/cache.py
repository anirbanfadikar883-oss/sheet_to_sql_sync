import time
import logging
import uuid
import redis.asyncio as aioredis
from src.config import settings

logger = logging.getLogger("deltasync.cache")

class CacheManager:
    def __init__(self):
        self.redis = None
        self.use_local_fallback = False
        
        # Local mock caches for zero-dependency runs
        self.local_hashes = {}          # Maps: deltasync:hash:{row_number} -> MD5 hash
        self.local_locks = {}           # Maps: deltasync:lock:{lock_name} -> (token, expire_at)
        self.lock_token = None          # Stores the active lock token for this process instance

    async def connect(self):
        """Attempts to connect to Redis. Falls back to in-memory dict cache if offline."""
        if self.redis:
            return

        try:
            logger.info("Attempting to connect to Redis cache pool...")
            self.redis = aioredis.Redis(
                host=settings.REDIS_HOST,
                port=settings.REDIS_PORT,
                decode_responses=True,
                socket_connect_timeout=2.0  # Quick timeout to trigger fallback
            )
            # Ping to verify active connection
            await self.redis.ping()
            self.use_local_fallback = False
            logger.info("Successfully connected to Redis cache pool.")
        except Exception as e:
            logger.warning(f"Failed to connect to Redis: {str(e)}. Falling back to local in-memory cache.")
            self.redis = None
            self.use_local_fallback = True

    async def disconnect(self):
        """Closes Redis connections gracefully."""
        if self.redis:
            logger.info("Closing Redis cache connection...")
            await self.redis.aclose()
            self.redis = None

    async def acquire_lock(self, lock_name: str, timeout: int = 60) -> bool:
        """
        Acquires a distributed lock.
        - Under Redis: Uses SETNX with UUID token values for security.
        - Under local mode: Mimics TTL lock logic in-memory.
        """
        lock_key = f"deltasync:lock:{lock_name}"
        self.lock_token = str(uuid.uuid4())
        now = time.time()

        if not self.use_local_fallback:
            try:
                # ex sets TTL in seconds, nx=True is SETNX (set only if key doesn't exist)
                success = await self.redis.set(lock_key, self.lock_token, nx=True, ex=timeout)
                if success:
                    logger.debug(f"Distributed lock '{lock_name}' acquired in Redis (TTL: {timeout}s).")
                    return True
                logger.warning(f"Lock '{lock_name}' already held in Redis. Sync process busy.")
                self.lock_token = None
                return False
            except Exception as e:
                logger.error(f"Redis lock error: {str(e)}. Defaulting to local lock check...")
                # Fallback to local if Redis dies during run

        # Local Lock logic (checking expiration)
        if lock_key in self.local_locks:
            _, expire_at = self.local_locks[lock_key]
            if now < expire_at:
                logger.warning(f"Local lock '{lock_name}' already held. Sync process busy.")
                self.lock_token = None
                return False

        # Acquire local lock
        self.local_locks[lock_key] = (self.lock_token, now + timeout)
        logger.debug(f"Local in-memory lock '{lock_name}' acquired (TTL: {timeout}s).")
        return True

    async def release_lock(self, lock_name: str):
        """
        Releases lock.
        Uses Lua scripting under Redis to ensure only the owner token can release the lock.
        """
        if not self.lock_token:
            return

        lock_key = f"deltasync:lock:{lock_name}"

        if not self.use_local_fallback:
            try:
                # Lua script checks if token stored in Redis matches our instance's token before deleting it.
                lua_release = """
                if redis.call("get", KEYS[1]) == ARGV[1] then
                    return redis.call("del", KEYS[1])
                else
                    return 0
                end
                """
                result = await self.redis.eval(lua_release, 1, lock_key, self.lock_token)
                self.lock_token = None
                logger.debug(f"Distributed Redis lock '{lock_name}' released. Release status: {result}")
                return
            except Exception as e:
                logger.error(f"Failed to release Redis lock: {str(e)}. Attempting local release fallback.")

        # Local release
        if lock_key in self.local_locks:
            token, _ = self.local_locks[lock_key]
            if token == self.lock_token:
                del self.local_locks[lock_key]
                logger.debug(f"Local lock '{lock_name}' released.")
        
        self.lock_token = None

    def _get_hash_key(self, row_number: int) -> str:
        return f"deltasync:hash:{row_number}"

    async def get_row_hashes(self, row_numbers: list[int]) -> list[str | None]:
        """Bulk fetches row MD5 hashes."""
        if not row_numbers:
            return []

        keys = [self._get_hash_key(row_num) for row_num in row_numbers]

        if not self.use_local_fallback:
            try:
                return await self.redis.mget(keys)
            except Exception as e:
                logger.error(f"Redis MGET failed: {str(e)}. Bypassing to local fallback cache.")

        # Return local in-memory hashes
        return [self.local_hashes.get(key) for key in keys]

    async def set_row_hashes(self, hash_mapping: dict[int, str]):
        """Bulk sets row MD5 hashes."""
        if not hash_mapping:
            return

        prefixed_mapping = {self._get_hash_key(row_num): h for row_num, h in hash_mapping.items()}

        if not self.use_local_fallback:
            try:
                await self.redis.mset(prefixed_mapping)
                return
            except Exception as e:
                logger.error(f"Redis MSET failed: {str(e)}. Saving to local fallback cache.")

        # Save to local in-memory dict
        self.local_hashes.update(prefixed_mapping)

cache = CacheManager()
