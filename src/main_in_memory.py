import os
import asyncio

# Configure local dry-run parameters via environment variables before loading settings
os.environ["DB_ENGINE"] = "sqlite"
os.environ["DB_SQLITE_PATH"] = "candidates_mock.db"
os.environ["USE_MOCK_SHEETS"] = "True"
os.environ["RATE_LIMIT_TOKENS"] = "100000"
os.environ["RATE_LIMIT_REFILL_RATE"] = "100000"

from src.main import run_pipeline

if __name__ == "__main__":
    try:
        # Run the standard pipeline with dry-run configurations
        asyncio.run(run_pipeline())
    finally:
        # Cleanup mock database file after execution to keep workspace clean
        mock_db_path = "candidates_mock.db"
        if os.path.exists(mock_db_path):
            try:
                os.remove(mock_db_path)
            except Exception:
                pass
