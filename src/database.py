import logging
import sqlite3
import datetime
import asyncpg
import aiosqlite
from src.config import settings

logger = logging.getLogger("deltasync.database")

class DatabaseManager:
    def __init__(self):
        # Postgres connection pool
        self.pg_pool = None
        # SQLite connection
        self.sqlite_conn = None

    async def connect(self):
        """Establish connection pool or connection based on configured engine."""
        if settings.DB_ENGINE == "postgres":
            if not self.pg_pool:
                logger.info("Initializing PostgreSQL database connection pool...")
                self.pg_pool = await asyncpg.create_pool(
                    user=settings.DB_USER,
                    password=settings.DB_PASSWORD,
                    database=settings.DB_NAME,
                    host=settings.DB_HOST,
                    port=settings.DB_PORT,
                    min_size=1,
                    max_size=10
                )
        else:
            if not self.sqlite_conn:
                logger.info(f"Initializing SQLite connection to local file '{settings.DB_SQLITE_PATH}'...")
                self.sqlite_conn = await aiosqlite.connect(settings.DB_SQLITE_PATH)
                self.sqlite_conn.row_factory = sqlite3.Row

    async def disconnect(self):
        """Close connection pools or open connections gracefully."""
        if self.pg_pool:
            logger.info("Closing PostgreSQL database connection pool...")
            await self.pg_pool.close()
            self.pg_pool = None
        if self.sqlite_conn:
            logger.info("Closing SQLite database connection...")
            await self.sqlite_conn.close()
            self.sqlite_conn = None

    async def init_db(self):
        """Run database migrations and schema checks."""
        await self.connect()
        logger.info(f"Running database schema check for engine '{settings.DB_ENGINE}'...")

        create_table_sql = """
            CREATE TABLE IF NOT EXISTS candidates (
                row_number INTEGER PRIMARY KEY,
                candidate_id VARCHAR(50),
                first_name VARCHAR(100),
                last_name VARCHAR(100),
                email VARCHAR(150),
                phone VARCHAR(30),
                alternate_phone VARCHAR(30),
                dob VARCHAR(30),
                gender VARCHAR(20),
                current_location VARCHAR(100),
                preferred_location VARCHAR(100),
                highest_qualification VARCHAR(100),
                graduation_year INTEGER,
                total_experience_years INTEGER,
                current_company VARCHAR(150),
                current_designation VARCHAR(150),
                current_ctc INTEGER,
                expected_ctc INTEGER,
                notice_period_days INTEGER,
                skills TEXT,
                resume_status VARCHAR(50),
                resume_path VARCHAR(255),
                recruiter_name VARCHAR(100),
                sourcing_channel VARCHAR(100),
                sourcing_date VARCHAR(30),
                screening_status VARCHAR(50),
                interview_date VARCHAR(30),
                interview_feedback TEXT,
                offer_status VARCHAR(50),
                joining_date VARCHAR(30),
                remarks TEXT,
                is_deleted BOOLEAN DEFAULT FALSE,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """

        if settings.DB_ENGINE == "postgres":
            async with self.pg_pool.acquire() as conn:
                await conn.execute(create_table_sql)
                await conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_phone ON candidates(phone);")
                await conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_cid ON candidates(candidate_id);")
        else:
            await self.sqlite_conn.execute(create_table_sql)
            await self.sqlite_conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_phone ON candidates(phone);")
            await self.sqlite_conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_cid ON candidates(candidate_id);")
            await self.sqlite_conn.commit()

        logger.info("Database schema checks completed.")

    async def upsert_candidates(self, candidates_data: list):
        """
        Executes a bulk upsert of candidate rows.
        Each candidate_data is a tuple containing the 32 schema values in order:
        (row_number, candidate_id, first_name, last_name, email, phone, alternate_phone, dob, gender,
         current_location, preferred_location, highest_qualification, graduation_year, total_experience_years,
         current_company, current_designation, current_ctc, expected_ctc, notice_period_days, skills,
         resume_status, resume_path, recruiter_name, sourcing_channel, sourcing_date, screening_status,
         interview_date, interview_feedback, offer_status, joining_date, remarks, is_deleted)
        """
        if not candidates_data:
            return

        columns = [
            "row_number", "candidate_id", "first_name", "last_name", "email", "phone",
            "alternate_phone", "dob", "gender", "current_location", "preferred_location",
            "highest_qualification", "graduation_year", "total_experience_years", "current_company", "current_designation",
            "current_ctc", "expected_ctc", "notice_period_days", "skills", "resume_status",
            "resume_path", "recruiter_name", "sourcing_channel", "sourcing_date", "screening_status",
            "interview_date", "interview_feedback", "offer_status", "joining_date", "remarks", "is_deleted"
        ]

        if settings.DB_ENGINE == "postgres":
            # Postgres bulk insert query with $1, $2, ... placeholders
            placeholders = ", ".join([f"${i}" for i in range(1, len(columns) + 1)])
            update_assignments = ", ".join([f"{col} = EXCLUDED.{col}" for col in columns if col != "row_number"])
            
            query = f"""
                INSERT INTO candidates ({", ".join(columns)}, updated_at)
                VALUES ({placeholders}, CURRENT_TIMESTAMP)
                ON CONFLICT (row_number)
                DO UPDATE SET
                    {update_assignments},
                    updated_at = CURRENT_TIMESTAMP;
            """
            async with self.pg_pool.acquire() as conn:
                await conn.executemany(query, candidates_data)
        else:
            # SQLite bulk insert query with ? placeholders
            placeholders = ", ".join(["?" for _ in range(len(columns))])
            update_assignments = ", ".join([f"{col} = excluded.{col}" for col in columns if col != "row_number"])
            
            query = f"""
                INSERT INTO candidates ({", ".join(columns)}, updated_at)
                VALUES ({placeholders}, CURRENT_TIMESTAMP)
                ON CONFLICT (row_number)
                DO UPDATE SET
                    {update_assignments},
                    updated_at = CURRENT_TIMESTAMP;
            """
            await self.sqlite_conn.executemany(query, candidates_data)
            await self.sqlite_conn.commit()

db = DatabaseManager()
