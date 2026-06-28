import pytest
import time
from unittest.mock import AsyncMock, patch
from src.rate_limiter import TokenBucketRateLimiter
from src.sync_engine import calculate_row_hash, SyncEngine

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
    
    assert 0.25 <= duration <= 0.45
    assert limiter.tokens <= 0.1

def test_calculate_row_hash():
    h1 = calculate_row_hash("Anirban", "+919876543210", "Screened")
    h2 = calculate_row_hash("Anirban", "+919876543210", "Screened")
    h3 = calculate_row_hash("Anirban", "+919876543210", "Offered")
    h4 = calculate_row_hash("Anirban ", "+919876543210", "Screened")  # Whitespace check
    
    assert h1 == h2
    assert h1 != h3
    assert h1 == h4  # Trim whitespace should match

@pytest.mark.asyncio
@patch("src.sync_engine.db")
@patch("src.sync_engine.cache")
async def test_sync_engine_cdc_behavior(mock_cache, mock_db):
    # Setup mocks
    mock_cache.acquire_lock = AsyncMock(return_value=True)
    mock_cache.release_lock = AsyncMock()
    
    # We mock cache get_row_hashes for 3 candidates:
    # CAN_00001: matches cached hash (skipped)
    # CAN_00002: mismatch cached hash (updated)
    # CAN_00003: missing cached hash (updated)
    cached_hash_1 = calculate_row_hash("A", "1", "Screened")
    cached_hash_2 = "stale_hash"
    mock_cache.get_row_hashes = AsyncMock(return_value=[cached_hash_1, cached_hash_2, None])
    mock_cache.set_row_hashes = AsyncMock()
    mock_db.upsert_candidates = AsyncMock()
    
    records = [
        {"candidate_id": "CAN_00001", "name": "A", "phone": "1", "status": "Screened"},
        {"candidate_id": "CAN_00002", "name": "B", "phone": "2", "status": "Screened"},
        {"candidate_id": "CAN_00003", "name": "C", "phone": "3", "status": "Screened"},
    ]
    
    limiter = TokenBucketRateLimiter(max_tokens=10, refill_rate=10)
    engine = SyncEngine(limiter)
    
    result = await engine.execute_sync(records)
    
    assert result["status"] == "success"
    metrics = result["metrics"]
    assert metrics["total_records"] == 3
    assert metrics["skipped"] == 1
    assert metrics["updated"] == 2
    
    # Verify DB upsert was called with updated records only (CAN_00002 and CAN_00003)
    mock_db.upsert_candidates.assert_called_once()
    upserted_args = mock_db.upsert_candidates.call_args[0][0]
    assert len(upserted_args) == 2
    assert upserted_args[0][0] == "CAN_00002"
    assert upserted_args[1][0] == "CAN_00003"
    
    # Verify Redis updated hashes for the modified records
    mock_cache.set_row_hashes.assert_called_once()
