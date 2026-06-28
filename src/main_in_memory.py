import asyncio
import logging
import sys
from unittest.mock import AsyncMock

# 1. Import db and cache instances to monkeypatch them for in-memory execution
from src.database import db
from src.cache import cache

# In-memory storage structures mimicking PostgreSQL and Redis
in_memory_db = {}       # Maps: candidate_id -> (name, phone, status)
in_memory_redis = {}    # Maps: candidate_id -> hash

# 2. Define stateful mock functions
async def mock_upsert_candidates(candidates_data):
    for candidate_id, name, phone, status in candidates_data:
        in_memory_db[candidate_id] = (name, phone, status)
    logger.info(f"[In-Memory DB] Upserted {len(candidates_data)} records. Total rows in DB: {len(in_memory_db)}")

async def mock_get_row_hashes(candidate_ids):
    return [in_memory_redis.get(cid) for cid in candidate_ids]

async def mock_set_row_hashes(hash_mapping):
    for cid, h in hash_mapping.items():
        in_memory_redis[cid] = h
    logger.debug(f"[In-Memory Redis] Updated {len(hash_mapping)} hashes. Total cached keys: {len(in_memory_redis)}")

# 3. Patch the database and cache managers
db.connect = AsyncMock()
db.disconnect = AsyncMock()
db.init_db = AsyncMock()
db.upsert_candidates = mock_upsert_candidates

cache.connect = AsyncMock()
cache.disconnect = AsyncMock()
cache.acquire_lock = AsyncMock(return_value=True)
cache.release_lock = AsyncMock()
cache.get_row_hashes = mock_get_row_hashes
cache.set_row_hashes = mock_set_row_hashes

# 4. Now import the rest of the application
from src.config import settings
from src.rate_limiter import TokenBucketRateLimiter
from src.sync_engine import SyncEngine
from src.main import generate_mock_records

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("deltasync.main_in_memory")

async def run_in_memory_pipeline():
    logger.info("Starting DeltaSync in-memory dry run...")
    logger.info("No PostgreSQL or Redis services required.")

    # Initialize rate limiter and engine
    rate_limiter = TokenBucketRateLimiter(
        max_tokens=settings.RATE_LIMIT_TOKENS,
        refill_rate=settings.RATE_LIMIT_REFILL_RATE
    )
    engine = SyncEngine(rate_limiter)

    # Run 1: Initial load (150 Records)
    # This will simulate writing 150 rows.
    logger.info("=== Run 1: Initial Sync (150 Records) ===")
    mock_source_1 = generate_mock_records(150)
    result_1 = await engine.execute_sync(mock_source_1)
    logger.info(f"Run 1 Metrics: {result_1['metrics']}")

    # Run 2: Redundant check (duplicate input, expect 100% skipped)
    # The MD5 check filters out all rows, resulting in 0 database writes.
    logger.info("=== Run 2: Redundant Sync (Same 150 Records) ===")
    result_2 = await engine.execute_sync(mock_source_1)
    logger.info(f"Run 2 Metrics: {result_2['metrics']}")

    # Run 3: Delta Load (30 Updates + 20 Additions)
    logger.info("=== Run 3: Delta Load (30 Updates + 20 Additions) ===")
    mock_source_3 = generate_mock_records(150)
    
    # Modify 30 records
    for i in range(30):
        mock_source_3[i]["status"] = "Offered"
        mock_source_3[i]["name"] = f"{mock_source_3[i]['name']} (Updated)"
        
    # Add 20 new records
    new_records = generate_mock_records(20, offset=150)
    mock_source_3.extend(new_records)
    
    result_3 = await engine.execute_sync(mock_source_3)
    logger.info(f"Run 3 Metrics: {result_3['metrics']}")
    
    # Visual Output: Print a sample of what got saved in the in-memory database and Redis cache
    logger.info("\n==================================================")
    logger.info("  IN-MEMORY DATABASE SNAPSHOT (Sample Candidates)")
    logger.info("==================================================")
    sample_cids = ["CAN_00001", "CAN_00002", "CAN_00030", "CAN_00150", "CAN_00170"]
    for cid in sample_cids:
        if cid in in_memory_db:
            name, phone, status = in_memory_db[cid]
            redis_hash = in_memory_redis.get(cid)
            logger.info(f"ID: {cid} | Name: {name:<28} | Phone: {phone:<12} | Status: {status:<10} | Redis Hash: {redis_hash}")
    logger.info("==================================================\n")
    
    logger.info("In-memory sync simulation complete.")

if __name__ == "__main__":
    asyncio.run(run_in_memory_pipeline())
