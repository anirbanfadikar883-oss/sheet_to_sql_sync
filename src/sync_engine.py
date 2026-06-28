import hashlib
import logging
from src.config import settings
from src.database import db
from src.cache import cache
from src.rate_limiter import TokenBucketRateLimiter

logger = logging.getLogger("deltasync.engine")

# Schema columns of the 30-column candidate grid (excluding row_number & metadata)
SCHEMA_COLUMNS = [
    "candidate_id", "first_name", "last_name", "email", "phone",
    "alternate_phone", "dob", "gender", "current_location", "preferred_location",
    "highest_qualification", "graduation_year", "total_experience_years", "current_company", "current_designation",
    "current_ctc", "expected_ctc", "notice_period_days", "skills", "resume_status",
    "resume_path", "recruiter_name", "sourcing_channel", "sourcing_date", "screening_status",
    "interview_date", "interview_feedback", "offer_status", "joining_date", "remarks"
]

def calculate_row_hash(record: dict) -> str:
    """Computes MD5 hash for candidate record columns."""
    normalized = "|".join([str(record.get(col, "")).strip() for col in SCHEMA_COLUMNS])
    return hashlib.md5(normalized.encode("utf-8")).hexdigest()

def is_row_empty(record: dict) -> bool:
    """Returns True if the core descriptive fields of a candidate row are empty."""
    core_fields = ["candidate_id", "first_name", "last_name", "phone"]
    return all(not str(record.get(col, "")).strip() for col in core_fields)

class SyncEngine:
    def __init__(self, rate_limiter: TokenBucketRateLimiter):
        self.rate_limiter = rate_limiter

    async def execute_sync(self, records: list[dict]) -> dict:
        """
        Executes Change Data Capture (CDC) synchronization.
        Uses cached row hashes to sync only modified rows.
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
            "skipped": 0,
            "soft_deleted": 0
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
        row_numbers = []
        record_hashes = {}
        empty_rows = {}

        for record in chunk:
            row_num = record["row_number"]
            row_numbers.append(row_num)
            
            # Check if row has been cleared by HR team members
            empty = is_row_empty(record)
            empty_rows[row_num] = empty
            
            if empty:
                # Clear hash so it gets matched if previously written
                record_hashes[row_num] = ""
            else:
                record_hashes[row_num] = calculate_row_hash(record)

        # 2. Fetch cached hashes from Redis/LocalCache by row_number
        cached_hashes = await cache.get_row_hashes(row_numbers)
        cache_map = dict(zip(row_numbers, cached_hashes))

        to_upsert = []
        redis_updates = {}

        for record in chunk:
            row_num = record["row_number"]
            current_hash = record_hashes[row_num]
            cached_hash = cache_map.get(row_num)

            # 3. MD5 Hash comparison
            if cached_hash == current_hash:
                stats["skipped"] += 1
                continue

            # If hash is mismatched/missing, process update
            is_deleted = empty_rows[row_num]
            
            # Pack parameters in correct database order
            data_tuple = (
                row_num,
                record.get("candidate_id", ""),
                record.get("first_name", ""),
                record.get("last_name", ""),
                record.get("email", ""),
                record.get("phone", ""),
                record.get("alternate_phone", ""),
                record.get("dob", ""),
                record.get("gender", ""),
                record.get("current_location", ""),
                record.get("preferred_location", ""),
                record.get("highest_qualification", ""),
                # Safe casting to int
                int(record.get("graduation_year", 0)) if str(record.get("graduation_year", 0)).strip().isdigit() else 0,
                int(record.get("total_experience_years", 0)) if str(record.get("total_experience_years", 0)).strip().isdigit() else 0,
                record.get("current_company", ""),
                record.get("current_designation", ""),
                int(record.get("current_ctc", 0)) if str(record.get("current_ctc", 0)).strip().isdigit() else 0,
                int(record.get("expected_ctc", 0)) if str(record.get("expected_ctc", 0)).strip().isdigit() else 0,
                int(record.get("notice_period_days", 0)) if str(record.get("notice_period_days", 0)).strip().isdigit() else 0,
                record.get("skills", ""),
                record.get("resume_status", ""),
                record.get("resume_path", ""),
                record.get("recruiter_name", ""),
                record.get("sourcing_channel", ""),
                record.get("sourcing_date", ""),
                record.get("screening_status", ""),
                record.get("interview_date", ""),
                record.get("interview_feedback", ""),
                record.get("offer_status", ""),
                record.get("joining_date", ""),
                record.get("remarks", ""),
                is_deleted
            )
            
            to_upsert.append(data_tuple)
            redis_updates[row_num] = current_hash
            
            if is_deleted:
                stats["soft_deleted"] += 1
            else:
                stats["updated"] += 1

        # 4. If we have updates, apply them under rate-limiting controls
        if to_upsert:
            # Throttle database write operations
            await self.rate_limiter.acquire(len(to_upsert))
            
            logger.info(f"Upserting {len(to_upsert)} rows to the SQL database...")
            await db.upsert_candidates(to_upsert)

            # Sync new hashes back to cache
            logger.debug(f"Updating {len(redis_updates)} row hashes in cache...")
            await cache.set_row_hashes(redis_updates)
