import pytest
import time
from unittest.mock import AsyncMock, patch
from src.rate_limiter import TokenBucketRateLimiter
from src.sync_engine import calculate_row_hash, is_row_empty, SyncEngine

def make_candidate_record(row_number: int, name: str, phone: str, status: str) -> dict:
    """Generates a complete 30-column dictionary for sync testing."""
    record = {
        "row_number": row_number,
        "candidate_id": f"CAN_{row_number:05d}",
        "first_name": name,
        "last_name": "Doe",
        "email": f"test.{row_number}@example.com",
        "phone": phone,
        "alternate_phone": "",
        "dob": "1995-01-01",
        "gender": "Male",
        "current_location": "Mumbai",
        "preferred_location": "Mumbai",
        "highest_qualification": "B.Sc.",
        "graduation_year": "2016",
        "total_experience_years": "2",
        "current_company": "Test Co",
        "current_designation": "Engineer",
        "current_ctc": "500000",
        "expected_ctc": "700000",
        "notice_period_days": "30",
        "skills": "Python, SQL",
        "resume_status": "Uploaded",
        "resume_path": f"/resumes/{row_number}.pdf",
        "recruiter_name": "Anirban",
        "sourcing_channel": "Direct",
        "sourcing_date": "2026-01-01",
        "screening_status": status,
        "interview_date": "",
        "interview_feedback": "",
        "offer_status": "",
        "joining_date": "",
        "remarks": "Test remarks"
    }
    return record

@pytest.mark.asyncio
async def test_rate_limiter_instant_consumption():
    # Bucket capacity 5, refill rate 1 per sec
    limiter = TokenBucketRateLimiter(max_tokens=5, refill_rate=1)
    
    start_time = time.monotonic()
    await limiter.acquire(3)
    duration = time.monotonic() - start_time
    
    # Instant acquisition should take less than 0.1s
    assert duration < 0.1
    assert limiter.tokens == 2

@pytest.mark.asyncio
async def test_rate_limiter_blocking():
    # Bucket capacity 2, refill rate 10 per sec
    # We acquire 5 tokens -> should sleep for ~3 tokens worth of time -> (3 / 10) = 0.3s
    limiter = TokenBucketRateLimiter(max_tokens=2, refill_rate=10)
    
    start_time = time.monotonic()
    await limiter.acquire(5)
    duration = time.monotonic() - start_time
    
    assert 0.25 <= duration <= 0.50
    assert limiter.tokens <= 0.1

def test_calculate_row_hash():
    r1 = make_candidate_record(2, "Anirban", "+919876543210", "Screened")
    r2 = make_candidate_record(2, "Anirban", "+919876543210", "Screened")
    r3 = make_candidate_record(2, "Anirban", "+919876543210", "Offered")
    
    # Check trimming
    r4 = make_candidate_record(2, "Anirban ", "+919876543210", "Screened")
    
    h1 = calculate_row_hash(r1)
    h2 = calculate_row_hash(r2)
    h3 = calculate_row_hash(r3)
    h4 = calculate_row_hash(r4)
    
    assert h1 == h2
    assert h1 != h3
    assert h1 == h4

def test_is_row_empty():
    empty_record = {"row_number": 5}
    loaded_record = make_candidate_record(5, "Anirban", "+919876543210", "Screened")
    
    assert is_row_empty(empty_record) is True
    assert is_row_empty(loaded_record) is False

@pytest.mark.asyncio
@patch("src.sync_engine.db")
@patch("src.sync_engine.cache")
async def test_sync_engine_cdc_behavior(mock_cache, mock_db):
    # Setup mocks
    mock_cache.acquire_lock = AsyncMock(return_value=True)
    mock_cache.release_lock = AsyncMock()
    
    # We mock cache get_row_hashes for 3 candidate rows:
    # Row 2: matches cached hash (skipped)
    # Row 3: mismatch cached hash (updated)
    # Row 4: empty/cleared row (soft-deleted)
    r1 = make_candidate_record(2, "A", "1", "Screened")
    r2 = make_candidate_record(3, "B", "2", "Screened")
    r3 = {"row_number": 4} # Cleared row
    
    cached_hash_2 = calculate_row_hash(r1)
    cached_hash_3 = "stale_hash"
    mock_cache.get_row_hashes = AsyncMock(return_value=[cached_hash_2, cached_hash_3, None])
    mock_cache.set_row_hashes = AsyncMock()
    mock_db.upsert_candidates = AsyncMock()
    
    records = [r1, r2, r3]
    
    limiter = TokenBucketRateLimiter(max_tokens=10, refill_rate=10)
    engine = SyncEngine(limiter)
    
    result = await engine.execute_sync(records)
    
    assert result["status"] == "success"
    metrics = result["metrics"]
    assert metrics["total_records"] == 3
    assert metrics["skipped"] == 1
    assert metrics["updated"] == 1
    assert metrics["soft_deleted"] == 1
    
    # Verify DB upsert was called with updated and deleted records (Rows 3 and 4)
    mock_db.upsert_candidates.assert_called_once()
    upserted_args = mock_db.upsert_candidates.call_args[0][0]
    assert len(upserted_args) == 2
    
    # Row 3 should be updated (is_deleted = False)
    assert upserted_args[0][0] == 3
    assert upserted_args[0][-1] is False
    
    # Row 4 should be soft-deleted (is_deleted = True)
    assert upserted_args[1][0] == 4
    assert upserted_args[1][-1] is True
    
    # Verify cache updated hashes
    mock_cache.set_row_hashes.assert_called_once()
