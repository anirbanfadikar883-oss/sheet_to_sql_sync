import logging
import asyncpg
from src.config import settings

logger = logging.getLogger("deltasync.database")

class DatabaseManager:
    def __init__(self):
        self.pool = None

    async def connect(self):
        if not self.pool:
            logger.info("Initializing PostgreSQL database connection pool...")
            self.pool = await asyncpg.create_pool(
                user=settings.DB_USER,
                password=settings.DB_PASSWORD,
                database=settings.DB_NAME,
                host=settings.DB_HOST,
                port=settings.DB_PORT,
                min_size=1,
                max_size=10
            )

    async def disconnect(self):
        if self.pool:
            logger.info("Closing PostgreSQL database connection pool...")
            await self.pool.close()
            self.pool = None

    async def init_db(self):
        await self.connect()
        logger.info("Running database migrations...")
        async with self.pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS candidates (
                    id SERIAL PRIMARY KEY,
                    candidate_id VARCHAR(50) UNIQUE NOT NULL,
                    name VARCHAR(100) NOT NULL,
                    phone VARCHAR(20) NOT NULL,
                    status VARCHAR(50) NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            # Create index on phone for fast lookups
            await conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_phone ON candidates(phone);")
            logger.info("Database schema checks completed.")

    async def upsert_candidates(self, candidates_data):
        """
        Bulk upsert list of tuples.
        Each candidate_data is a tuple of (candidate_id, name, phone, status)
        """
        query = """
            INSERT INTO candidates (candidate_id, name, phone, status, updated_at)
            VALUES ($1, $2, $3, $4, CURRENT_TIMESTAMP)
            ON CONFLICT (candidate_id)
            DO UPDATE SET
                name = EXCLUDED.name,
                phone = EXCLUDED.phone,
                status = EXCLUDED.status,
                updated_at = CURRENT_TIMESTAMP;
        """
        async with self.pool.acquire() as conn:
            # executemany runs efficient batch inserts
            await conn.executemany(query, candidates_data)

db = DatabaseManager()
