import sys
import time
import argparse
import logging
from datetime import datetime
from src.config import settings
from src.database import db
from src.sheets_client import sheets_client
from src.sync_engine import SyncEngine

# Configure structured console logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("deltasync.main")

def run_sync_cycle():
    start_time = time.monotonic()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    try:
        # 1. Fetch records (Live Google Sheet or Local CSV)
        records = sheets_client.fetch_records()
        
        # 2. Run sync engine
        engine = SyncEngine()
        metrics = engine.execute_sync(records)
        
        duration = time.monotonic() - start_time
        
        # Print output in the requested clean layout
        print(f"\n[{timestamp}] Sync complete.")
        print(f"  Total rows   : {metrics['total_records']}")
        print(f"  Updated      : {metrics['updated']}")
        print(f"  Skipped      : {metrics['skipped']}")
        print(f"  Soft-deleted : {metrics['soft_deleted']}")
        print(f"  Duration     : {duration:.2f}s\n")
        
    except Exception as e:
        logger.error(f"Sync cycle failed: {str(e)}", exc_info=True)

def main():
    parser = argparse.ArgumentParser(description="DeltaSync - Google Sheets to SQLite Sync Engine")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run synchronization once and exit immediately."
    )
    args = parser.parse_args()

    logger.info("==================================================")
    logger.info("   DeltaSync Pipeline Initialize (Synchronous)   ")
    logger.info("==================================================")
    logger.info(f"APP_MODE:       {settings.APP_MODE.upper()}")
    logger.info(f"DB Path:        {settings.DB_PATH}")
    if settings.APP_MODE == "live":
        logger.info(f"Sheet Key:      {settings.GOOGLE_SHEET_KEY}")
        logger.info(f"Sheet Tab:      {settings.GOOGLE_SHEET_TAB}")
    else:
        logger.info(f"Mock CSV Path:  {settings.CSV_PATH}")
    logger.info("==================================================")

    # Initialize DB (creates tables and connection)
    db.init_db()

    try:
        if args.once:
            logger.info("Running single sync cycle (--once)...")
            run_sync_cycle()
        else:
            logger.info(f"Starting scheduler loop (Sync interval: {settings.SYNC_INTERVAL_SECONDS}s).")
            logger.info("Press Ctrl+C to terminate.")
            while True:
                run_sync_cycle()
                time.sleep(settings.SYNC_INTERVAL_SECONDS)
    except KeyboardInterrupt:
        logger.info("Scheduler interrupted by user. Exiting...")
    finally:
        db.disconnect()
        logger.info("DeltaSync Pipeline shutdown.")

if __name__ == "__main__":
    main()
