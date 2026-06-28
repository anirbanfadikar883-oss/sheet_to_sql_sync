import hashlib
import logging
from src.config import settings
from src.database import db
from src.cache import cache
from src.rate_limiter import TokenBucketRateLimiter

logger = logging.getLogger("deltasync.engine")

def calculate_row_hash(name: str, phone: str, status: str) -> str:
    """Computes MD5 hash for candidate record data columns."""
    normalized = f"{str(name).strip()}|{str(phone).strip()}|{str(status).strip()}"
    return hashlib.md5(normalized.encode("utf-8")).hexdigest()

class SyncEngine:
    def __init__(self, rate_limiter: TokenBucketRateLimiter):
        self.rate_limiter = rate_limiter

    async def execute_sync(self, records: list[dict]) -> dict:
        """
        Executes Change Data Capture (CDC) synchronization.
        Uses Redis to filter out unchanged rows and performs batch updates to PostgreSQL.
        """
        lock_name = "candidate_sync"
        
        # 1. Acquire distributed lock to prevent concurrent collisions
        acquired = await cache.acquire_lock(lock_name, timeout=120)
        if not acquired:
            return {"status": "error", "message": "Failed to acquire lock. Sync already running."}

        stats = {
            "total_records": len(records),
            "processed": 0,
            "updated": 0,
            "skipped": 0
        }

        try:
            batch_size = settings.SYNC_BATCH_SIZE
            # Process records in chunks
            for i in range(0, len(records), batch_size):
                chunk = records[i:i + batch_size]
                await self._sync_chunk(chunk, stats)
                stats["processed"] += len(chunk)
                logger.info(f"Synchronized progress: {stats['processed']}/{stats['total_records']} records.")

            return {
                "status": "success",
                "metrics": stats
            }
        except Exception as e:
            logger.error(f"Error occurred during synchronization: {str(e)}", exc_info=True)
            raise e
        finally:
            # 5. Release distributed lock
            await cache.release_lock(lock_name)

    async def _sync_chunk(self, chunk: list[dict], stats: dict):
        # Pre-compute hashes and map them
        candidate_ids = []
        record_hashes = {}
        for record in chunk:
            cid = record["candidate_id"]
            name = record["name"]
            phone = record["phone"]
            status = record["status"]
            candidate_ids.append(cid)
            record_hashes[cid] = calculate_row_hash(name, phone, status)

        # 2. Bulk fetch cached hashes from Redis
        cached_hashes = await cache.get_row_hashes(candidate_ids)
        # Create mapping of candidate_id -> cached_hash
        cache_map = dict(zip(candidate_ids, cached_hashes))

        to_upsert = []
        redis_updates = {}

        for record in chunk:
            cid = record["candidate_id"]
            current_hash = record_hashes[cid]
            cached_hash = cache_map.get(cid)

            # 3. MD5 Hash comparison
            if cached_hash == current_hash:
                stats["skipped"] += 1
                logger.debug(f"Candidate {cid} hash matches. Skipping database write.")
            else:
                # Mismatch or missing -> queue for update
                to_upsert.append((
                    cid,
                    record["name"],
                    record["phone"],
                    record["status"]
                ))
                redis_updates[cid] = current_hash
                stats["updated"] += 1

        # 4. If we have updates, apply them under rate-limiting controls
        if to_upsert:
            # Rate limiting check: acquire 1 token per updated candidate
            await self.rate_limiter.acquire(len(to_upsert))
            
            # Execute batch insert/update to Postgres
            logger.info(f"Upserting {len(to_upsert)} records to database...")
            await db.upsert_candidates(to_upsert)

            # Sync new hashes back to Redis
            logger.debug(f"Updating {len(redis_updates)} row hashes in Redis cache...")
            await cache.set_row_hashes(redis_updates)
