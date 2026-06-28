# DeltaSync: High-Throughput Change Data Capture (CDC) Sync Engine

DeltaSync is a production-grade, fully asynchronous data synchronization service built in Python. It replicates raw, rate-limited datasets (such as Google Sheets, CSV dumps, or external SaaS webhooks) into a relational database (PostgreSQL) under strict API write quotas.

By utilizing **Redis-based Change Data Capture (CDC)**, DeltaSync computes MD5 hashes of row payloads to filter out duplicate records instantly. This architecture reduces expensive database operations and protects downstream APIs from quota exhaustion.

---

## 🚀 Key Architectural Highlights

*   **Change Data Capture (CDC):** Uses in-memory Redis keys to store and check MD5 hashes of row contents, enabling bulk delta detection and filtering unchanged data in $O(1)$ time.
*   **Asynchronous I/O Execution:** Built entirely on Python's `asyncio`, utilizing `asyncpg` for PostgreSQL connection pooling and `redis.asyncio` for non-blocking caching operations.
*   **Distributed Locking:** Prevents sync-process collisions and race conditions during concurrent runs using a Redis-backed mutual exclusion (mutex) lock with Time-To-Live (TTL) auto-release.
*   **Token Bucket Rate Limiter:** Implements a custom asynchronous Token Bucket algorithm with chunk-splitting to safely execute updates within the constraints of third-party API rate limits.
*   **Dry-Run In-Memory Simulation:** Includes a stateful mock runner using runtime monkeypatching to simulate pipeline runs and rate-limiting behaviors with zero dependencies.
*   **Containerized Infrastructure:** Pre-configured Docker Compose file to spin up localized PostgreSQL and Redis containers with persistent volume mounts.

---

## 🛠️ Tech Stack

*   **Language:** Python 3.10+
*   **Primary Database:** PostgreSQL 16
*   **In-Memory Cache & Lock Manager:** Redis 7
*   **Database Client:** `asyncpg` (Asynchronous driver)
*   **Config Validation:** `pydantic-settings`
*   **Testing Suite:** `pytest`, `pytest-asyncio`

---

## 📂 Project Directory Structure

```text
sheet_to_sql_sync/
  ├── docker-compose.yml       # Sets up local PostgreSQL and Redis containers
  ├── requirements.txt         # Package dependencies
  ├── .env.example             # Template for local environment configs
  ├── src/
  │    ├── __init__.py
  │    ├── config.py           # Config validation using Pydantic Settings
  │    ├── database.py         # PostgreSQL connection pool and batch queries
  │    ├── cache.py            # Redis bulk hash operations & distributed locks
  │    ├── rate_limiter.py     # Token Bucket rate limiter with chunk splitting
  │    ├── sync_engine.py      # Core Change Data Capture CDC algorithm
  │    ├── main.py             # Containerized simulation orchestrator
  │    └── main_in_memory.py   # Dependency-free dry-run orchestrator
  └── tests/
       ├── __init__.py
       └── test_sync.py        # Async test suite utilizing unittest mocks
```

---

## ⚙️ Quickstart Guide

### Prerequites
*   Python 3.10 or higher
*   Docker Desktop (Optional, only for database-backed runs)

### 1. Installation & Environment Setup
Clone the repository and set up a Python virtual environment:
```bash
git clone https://github.com/<your-username>/sheet-to-sql-sync.git
cd sheet-to-sql-sync
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Run the In-Memory Simulation (Dry Run)
Execute the dry-run simulation immediately to watch the CDC engine and rate-limiter in action without spinning up PostgreSQL or Redis:
```bash
python -m src.main_in_memory
```

### 3. Run Containerized Production Mode
When Docker Desktop is running, launch the backing database and cache containers:
```bash
docker compose up -d
```
Then run the production pipeline:
```bash
python -m src.main
```

### 4. Execute the Test Suite
Verify the logical correctness of the synchronization engine and rate limiter:
```bash
python -m pytest
```
