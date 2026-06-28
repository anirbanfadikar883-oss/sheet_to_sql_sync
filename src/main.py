import asyncio
import logging
import sys
import time
from src.config import settings
from src.database import db
from src.cache import cache
from src.sheets_client import sheets_client
from src.rate_limiter import TokenBucketRateLimiter
from src.sync_engine import SyncEngine

# Configure structured console logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("deltasync.main")

async def run_pipeline():
    logger.info("==================================================")
    logger.info("        DeltaSync Pipeline Starting              ")
    logger.info("==================================================")
    logger.info(f"Database Engine: {settings.DB_ENGINE.upper()}")
    logger.info(f"Sheets Mode:     {'MOCK (CSV)' if settings.USE_MOCK_SHEETS else 'LIVE (Google Sheets API)'}")
    
    # 1. Connect to Database (SQLite / Postgres) and Cache (In-Memory / Redis)
    await db.init_db()
    await cache.connect()

    # 2. Fetch candidate rows (Live Google Sheet or Local CSV)
    start_fetch = time.monotonic()
    records = await sheets_client.fetch_records()
    fetch_duration = time.monotonic() - start_fetch
    logger.info(f"Fetched {len(records)} candidate rows in {fetch_duration:.2f}s.")

    if not records:
        logger.warning("No records found to synchronize.")
        await db.disconnect()
        await cache.disconnect()
        return

    # 3. Initialize Token Bucket Rate Limiter and Sync Engine
    # RATE_LIMIT_TOKENS sets the maximum bucket capacity.
    # RATE_LIMIT_REFILL_RATE sets tokens refilled per second.
    rate_limiter = TokenBucketRateLimiter(
        max_tokens=settings.RATE_LIMIT_TOKENS,
        refill_rate=settings.RATE_LIMIT_REFILL_RATE
    )
    engine = SyncEngine(rate_limiter)

    try:
        # Run 1: Main synchronization
        logger.info("=== Starting CDC Synchronization Run ===")
        start_sync = time.monotonic()
        result = await engine.execute_sync(records)
        sync_duration = time.monotonic() - start_sync
        
        logger.info(f"Sync complete in {sync_duration:.2f}s.")
        logger.info(f"Metrics: {result.get('metrics', {})}")

        # Run 2: Redundant check (runs CDC immediately again)
        # Hash checks should instantly skip 100% of the rows.
        logger.info("=== Starting Redundant CDC Verification Run ===")
        start_sync_2 = time.monotonic()
        result_2 = await engine.execute_sync(records)
        sync_duration_2 = time.monotonic() - start_sync_2
        
        logger.info(f"Verification complete in {sync_duration_2:.2f}s (All operations should be skipped).")
        logger.info(f"Metrics: {result_2.get('metrics', {})}")

    except Exception as e:
        logger.error(f"Pipeline execution crashed: {str(e)}", exc_info=True)
    finally:
        # 4. Gracefully disconnect database and cache
        await db.disconnect()
        await cache.disconnect()
        logger.info("DeltaSync Pipeline execution complete.")
        logger.info("==================================================")

if __name__ == "__main__":
    asyncio.run(run_pipeline())
