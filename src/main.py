import asyncio
import logging
import sys
from src.config import settings
from src.database import db
from src.cache import cache
from src.rate_limiter import TokenBucketRateLimiter
from src.sync_engine import SyncEngine

# Configure structured console logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("deltasync.main")

def generate_mock_records(count: int, offset: int = 0) -> list[dict]:
    """Generates a list of mock candidate dictionaries representing sheet rows."""
    records = []
    for idx in range(1 + offset, count + 1 + offset):
        records.append({
            "candidate_id": f"CAN_{idx:05d}",
            "name": f"Candidate Name {idx}",
            "phone": f"+9198765{idx:05d}"[-10:],  # Extract last 10 digits as normalized phone
            "status": "Screened"
        })
    return records

async def run_pipeline():
    logger.info("Starting DeltaSync pipeline execution...")

    # 1. Connect to PostgreSQL and Redis
    await db.init_db()
    await cache.connect()

    # 2. Initialize Token Bucket Rate Limiter and Sync Engine
    # Using configured settings. Adjust in .env to speed up / slow down sync speed.
    rate_limiter = TokenBucketRateLimiter(
        max_tokens=settings.RATE_LIMIT_TOKENS,
        refill_rate=settings.RATE_LIMIT_REFILL_RATE
    )
    engine = SyncEngine(rate_limiter)

    try:
        # Run 1: Initial load (150 Records)
        # With default RATE_LIMIT_TOKENS=100 and RATE_LIMIT_REFILL_RATE=10, 
        # this will consume 100 tokens instantly and block for ~5.0 seconds to refill the remaining 50.
        logger.info("=== Run 1: Initial Sync (150 Records) ===")
        mock_source_1 = generate_mock_records(150)
        result_1 = await engine.execute_sync(mock_source_1)
        logger.info(f"Run 1 Metrics: {result_1['metrics']}")

        # Run 2: Redundant check (duplicate input, expect 100% skipped, 0 database writes)
        # This execution will bypass database operations and rate limiting, returning instantly.
        logger.info("=== Run 2: Redundant Sync (Same 150 Records) ===")
        result_2 = await engine.execute_sync(mock_source_1)
        logger.info(f"Run 2 Metrics: {result_2['metrics']}")

        # Run 3: Delta Load (30 Updates + 20 Additions)
        # Modify 30 existing records, add 20 completely new records. Total updates = 50.
        # Since 50 <= 100 token bucket capacity, it completes immediately.
        logger.info("=== Run 3: Delta Load (30 Updates + 20 Additions) ===")
        mock_source_3 = generate_mock_records(150)  # Reset source base
        
        # Modify 30 records
        for i in range(30):
            mock_source_3[i]["status"] = "Offered"
            mock_source_3[i]["name"] = f"{mock_source_3[i]['name']} (Updated)"
            
        # Add 20 new records
        new_records = generate_mock_records(20, offset=150)
        mock_source_3.extend(new_records)
        
        result_3 = await engine.execute_sync(mock_source_3)
        logger.info(f"Run 3 Metrics: {result_3['metrics']}")

    except Exception as e:
        logger.error(f"Pipeline crashed: {str(e)}")
    finally:
        # 3. Gracefully disconnect from database and cache connections
        await db.disconnect()
        await cache.disconnect()
        logger.info("Pipeline execution completed.")

if __name__ == "__main__":
    asyncio.run(run_pipeline())
