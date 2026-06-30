import sqlite3
import logging
from src.config import settings

logger = logging.getLogger("deltasync.database")

class DatabaseManager:
    def __init__(self):
        self.conn = None

    def connect(self):
        """Establish SQLite connection."""
        if not self.conn:
            db_path = settings.DB_PATH
            logger.info(f"Connecting to SQLite database: {db_path}")
            self.conn = sqlite3.connect(db_path)
            self.conn.row_factory = sqlite3.Row
        return self.conn

    def disconnect(self):
        """Close SQLite connection."""
        if self.conn:
            logger.info("Closing SQLite connection.")
            self.conn.close()
            self.conn = None

    def init_db(self):
        """Initialize database schema."""
        self.connect()
        cursor = self.conn.cursor()
        
        # Target sync table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS candidates (
                row_number   INTEGER PRIMARY KEY,
                candidate_id TEXT,
                full_name    TEXT,
                phone        TEXT,
                email        TEXT,
                status       TEXT,
                recruiter    TEXT,
                interview_date TEXT,
                remarks      TEXT,
                is_deleted   INTEGER DEFAULT 0,
                updated_at   TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # CDC Row hash store
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS row_hashes (
                row_number   INTEGER PRIMARY KEY,
                md5_hash     TEXT NOT NULL,
                synced_at    TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        
        # Indexes for query optimization
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_candidates_phone ON candidates(phone);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_candidates_cid ON candidates(candidate_id);")
        
        self.conn.commit()
        logger.info("SQLite database initialized successfully.")

    def get_hashes(self, row_numbers: list) -> dict:
        """Bulk fetch cached row hashes for specified row numbers."""
        if not row_numbers:
            return {}
        
        self.connect()
        cursor = self.conn.cursor()
        
        # SQLite parameter binding limit is 999. Chunk to be safe.
        chunk_size = 500
        hash_map = {}
        
        for i in range(0, len(row_numbers), chunk_size):
            chunk = row_numbers[i:i + chunk_size]
            placeholders = ",".join(["?"] * len(chunk))
            query = f"SELECT row_number, md5_hash FROM row_hashes WHERE row_number IN ({placeholders})"
            cursor.execute(query, chunk)
            rows = cursor.fetchall()
            for r in rows:
                hash_map[r["row_number"]] = r["md5_hash"]
                
        return hash_map

    def upsert_candidates(self, batch: list):
        """
        Bulk upserts candidate records.
        Each record tuple: (row_number, candidate_id, full_name, phone, email, status, recruiter, interview_date, remarks, is_deleted)
        """
        if not batch:
            return
        
        self.connect()
        cursor = self.conn.cursor()
        
        query = """
            INSERT INTO candidates (
                row_number, candidate_id, full_name, phone, email, 
                status, recruiter, interview_date, remarks, is_deleted, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(row_number) DO UPDATE SET
                candidate_id=excluded.candidate_id,
                full_name=excluded.full_name,
                phone=excluded.phone,
                email=excluded.email,
                status=excluded.status,
                recruiter=excluded.recruiter,
                interview_date=excluded.interview_date,
                remarks=excluded.remarks,
                is_deleted=excluded.is_deleted,
                updated_at=CURRENT_TIMESTAMP
        """
        cursor.executemany(query, batch)
        self.conn.commit()
        logger.info(f"Upserted {len(batch)} candidate records to DB.")

    def set_hashes(self, hash_map: dict):
        """Bulk upsert row hashes."""
        if not hash_map:
            return
        
        self.connect()
        cursor = self.conn.cursor()
        
        batch = [(row_num, md5_hash) for row_num, md5_hash in hash_map.items()]
        
        query = """
            INSERT INTO row_hashes (row_number, md5_hash, synced_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(row_number) DO UPDATE SET
                md5_hash=excluded.md5_hash,
                synced_at=CURRENT_TIMESTAMP
        """
        cursor.executemany(query, batch)
        self.conn.commit()
        logger.debug(f"Saved {len(hash_map)} hashes to row_hashes table.")

db = DatabaseManager()
