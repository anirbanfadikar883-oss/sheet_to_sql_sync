# DeltaSync: High-Throughput Google Sheets to SQL Sync Engine

DeltaSync is a production-grade, highly modular, fully asynchronous Change Data Capture (CDC) service written in Python. It synchronizes tabular spreadsheets (such as live Google Sheets edited by HR teams) into a relational database (PostgreSQL or SQLite) under strict API write quotas.

To enable easy local development and cross-environment portability, DeltaSync is designed with **automatic local fallbacks**:
*   **Database Fallback:** Uses SQLite locally if PostgreSQL is offline or unconfigured.
*   **Caching & Lock Fallback:** Uses an in-memory dictionary-based caching/lock system if Redis is offline or unconfigured.
*   **API Client Fallback:** Fallback to reading locally generated mock CSV data if Google Sheets credentials are not configured.

---

## 🚀 Key Architectural Highlights

*   **Change Data Capture (CDC):** Uses MD5 hashes computed dynamically over all 30 candidate data columns to filter out duplicate records in $O(1)$ time, protecting downstream APIs and database connections from excessive operations.
*   **Row-Number Primary Key:** HR team members frequently add, remove, or modify candidate columns. By using the spreadsheet's **row number** (1-indexed) as the true SQL primary key, the pipeline maintains strict row positioning alignment and eliminates candidate duplicate appends.
*   **Soft Deletions:** If an HR user clears a row's core information (first name, phone, candidate ID) in Google Sheets, the engine detects this and maps it as `is_deleted = TRUE` in the database, preserving historical candidate profiles.
*   **API Resilience Guard (`safe_api_call`):** Protects sheet API reads from exhaustion by wrapping `gspread` requests in an exponential backoff retry handler that handles `HTTP 429` (Too Many Requests) and `HTTP 503` (Service Unavailable) codes.
*   **Token Bucket Rate Limiter:** An asynchronous Token Bucket limiter with automatic chunk splitting, allowing large transactions to be safely throttled.

---

## 🛠️ Tech Stack & Dependencies

*   **Language:** Python 3.10+
*   **Relational Database:** PostgreSQL 16 (Production) / SQLite 3 (Local Fallback)
*   **In-Memory Cache & Lock:** Redis 7 (Production) / In-memory python dictionary (Local Fallback)
*   **Database Clients:** `asyncpg` (Postgres) / `aiosqlite` (SQLite)
*   **Google Sheets Integration:** `gspread` & `google-auth`
*   **Config Validation:** `pydantic-settings`
*   **Testing Suite:** `pytest`, `pytest-asyncio`

---

## 📂 Project Directory Structure

```text
sheet_to_sql_sync/
  ├── docker-compose.yml       # Production-ready PostgreSQL and Redis containers
  ├── requirements.txt         # Package dependencies (gspread, aiosqlite, asyncpg, etc.)
  ├── .env.example             # Configuration template for local/production environments
  ├── .env                     # Current active runtime environment configurations
  ├── scripts/
  │    └── generate_dummy_csv.py  # Utility to generate 10,000+ row candidate test data
  ├── src/
  │    ├── __init__.py
  │    ├── config.py           # Configuration management via Pydantic settings
  │    ├── sheets_client.py    # Google Sheets API client with safe retries & CSV fallback
  │    ├── database.py         # Dual SQL database adapter (PostgreSQL + SQLite)
  │    ├── cache.py            # Dual cache manager (Redis + local in-memory lock/hashes)
  │    ├── rate_limiter.py     # Asynchronous Token Bucket rate limiter
  │    ├── sync_engine.py      # MD5-based CDC sync logic & soft-delete triggers
  │    ├── main.py             # Main pipeline orchestrator (loads config, executes runs)
  │    └── main_in_memory.py   # Zero-dependency local dry-run launcher
  └── tests/
       ├── __init__.py
       └── test_sync.py        # Complete async test suite (tests limiter, hashing, and CDC)
```

---

## ⚙️ Quickstart Guide

### 1. Installation & Environment Setup
Clone the repository and set up a Python virtual environment:
```bash
# Set up virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install required dependencies
pip install -r requirements.txt
```

### 2. Generate and Import Test Data (10,000+ rows, 30 columns)
Generate a massive candidate sheet containing 10,000 realistic rows:
```bash
python scripts/generate_dummy_csv.py
```
This generates a file named `candidates_dummy.csv` in the root folder.
*   **To sync locally:** The pipeline will automatically read from this local CSV if `USE_MOCK_SHEETS=true` or if credentials are missing.
*   **To sync live:** Go to Google Sheets, create a new spreadsheet, click **File** -> **Import** -> **Upload**, upload `candidates_dummy.csv`, and choose **Replace spreadsheet**. Copy your spreadsheet's key from the URL and paste it into the `GOOGLE_SHEET_KEY` variable in `.env`.

### 3. Run Local Mock Mode (Zero Configuration Required)
Test the pipeline immediately with zero service dependencies (uses local SQLite + local CSV reader + local memory cache):
```bash
python -m src.main_in_memory
```
This will sync the mock CSV data into a local `candidates_mock.db` SQLite file, print processing metrics, and then clean up the file.

### 4. Run Production Mode (PostgreSQL + Redis + Google Sheets)
1. Ensure Docker is running. Start the database and cache container services:
   ```bash
   docker compose up -d
   ```
2. Place your Google Sheets API Service Account key JSON in the project root as `service_account.json`.
3. Edit your `.env` configuration file:
   ```env
   DB_ENGINE=postgres
   USE_MOCK_SHEETS=false
   GOOGLE_SHEET_KEY=your_spreadsheet_key_here
   GOOGLE_SHEET_TAB=Sheet1
   ```
4. Run the production pipeline:
   ```bash
   python -m src.main
   ```

### 5. Run the Test Suite
Ensure the logical correctness of the synchronization system, rate limiter, and CDC engine:
```bash
python -m pytest
```
