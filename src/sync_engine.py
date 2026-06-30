import hashlib
import logging
from src.database import db

logger = logging.getLogger("deltasync.engine")

# The 8 data columns used for candidate tracking and MD5 computation
SCHEMA_COLUMNS = [
    "candidate_id",
    "full_name",
    "phone",
    "email",
    "status",
    "recruiter",
    "interview_date",
    "remarks"
]

def calculate_row_hash(record: dict) -> str:
    """Computes MD5 hash for candidate record columns."""
    normalized = "|".join([str(record.get(col, "")).strip() for col in SCHEMA_COLUMNS])
    return hashlib.md5(normalized.encode("utf-8")).hexdigest()

def is_row_empty(record: dict) -> bool:
    """
    Returns True if the core descriptive fields of a candidate row are empty.
    For HR spreadsheets, we check full_name, phone, and candidate_id.
    """
    core_fields = ["candidate_id", "full_name", "phone"]
    return all(not str(record.get(col, "")).strip() for col in core_fields)

class SyncEngine:
    def __init__(self):
        pass

    def execute_sync(self, records: list[dict]) -> dict:
        """
        Executes Change Data Capture (CDC) synchronization.
        Uses SQLite row_hashes table to sync only new/modified rows and soft-delete cleared rows.
        """
        stats = {
            "total_records": len(records),
            "updated": 0,
            "skipped": 0,
            "soft_deleted": 0
        }

        if not records:
            return stats

        # Extract all incoming row numbers
        row_numbers = [record["row_number"] for record in records]
        
        # Bulk fetch cached hashes from SQLite
        cached_hashes = db.get_hashes(row_numbers)

        to_upsert = []
        hash_updates = {}

        for record in records:
            row_num = record["row_number"]
            empty = is_row_empty(record)
            
            # Determine current hash
            if empty:
                current_hash = "EMPTY"  # Special sentinel for cleared/empty rows
            else:
                current_hash = calculate_row_hash(record)

            cached_hash = cached_hashes.get(row_num)

            # 1. If row is empty and has never been in the database, skip it.
            # (Prevents importing hundreds of blank trailing rows from Google Sheets)
            if empty and cached_hash is None:
                stats["skipped"] += 1
                continue

            # 2. If current MD5 hash matches cached hash, skip database update
            if cached_hash == current_hash:
                stats["skipped"] += 1
                continue

            # 3. Mismatch or new record: prepare for sync
            is_deleted = 1 if empty else 0
            
            # Assemble data tuple in database order
            data_tuple = (
                row_num,
                record.get("candidate_id", ""),
                record.get("full_name", ""),
                record.get("phone", ""),
                record.get("email", ""),
                record.get("status", ""),
                record.get("recruiter", ""),
                record.get("interview_date", ""),
                record.get("remarks", ""),
                is_deleted
            )
            
            to_upsert.append(data_tuple)
            hash_updates[row_num] = current_hash

            if is_deleted:
                stats["soft_deleted"] += 1
            else:
                stats["updated"] += 1

        # 4. Perform batch database updates if there are modifications
        if to_upsert:
            logger.info(f"Writing {len(to_upsert)} changed rows to the SQL database...")
            db.upsert_candidates(to_upsert)
            db.set_hashes(hash_updates)

        return stats
