# Google Sheets to SQL Sync Engine (sheet_to_sql_sync)

A synchronous Python utility designed to synchronize candidate spreadsheets to a local SQL database (SQLite) using a Change Data Capture (CDC) engine based on MD5 hashing. 

This repository is built as an honest, defensible portfolio piece mirroring the exact production patterns and design decisions implemented in a recruitment automation pipeline at Finploy.

---

## What Problem This Solves
In early-stage recruitment environments, non-technical HR teams work directly inside Google Sheets to manage candidate pipelines, edit records, and update recruitment remarks. However, directly querying sheets for analytics, matching candidates, or building historical reports is slow, rate-limited, and fragile. 

This utility bridges that gap by running a scheduler that continuously reads the Google Sheet and updates a SQLite candidate database, enabling:
- High-performance SQL queries, reporting, and downstream data integration.
- A reliable audit trail of edits and updates.
- Decoupling operational workflows (Google Sheets) from data consumers.

---

## Key Design Decisions & Architecture

### 1. MD5 Change Data Capture (CDC)
The Google Sheets API has strict rate limits. Reading all rows and performing cell-by-cell SQL upserts is incredibly slow and database-intensive. To resolve this, this utility computes a single MD5 hash from the data columns of each row. 
By comparing this hash against a persistent local database table (`row_hashes`), the engine instantly identifies which rows have changed, skipping database writes for all unchanged rows.

### 2. Row Number (`row_number`) as the SQL Primary Key
HR teams frequently insert and delete rows, or update names/emails. Using candidate IDs or emails as primary keys leads to key conflicts and index corruption when structural changes occur in the sheet. 
Using the sheet's `row_number` as the SQL primary key ensures that the database matches the positional reality of the spreadsheet, making updates and troubleshooting predictable.

### 3. Core Field Soft-Deletion
If an HR team member clears or deletes a row in the spreadsheet, it should not silently vanish from the SQL database, as this would break downstream analytics and history tracking. 
When the core candidate fields (`candidate_id`, `full_name`, `phone`) are detected as blank, the sync engine marks `is_deleted = 1` in the database, preserving the row position and previous metadata while marking the candidate as deleted.

### 4. API Resilience and Retry Backoff
To harden the sync engine against transient network failures and Google API quota limits (HTTP 429 and 503 errors), all client worksheet calls are wrapped in a robust, synchronous retry wrapper (`safe_api_call`) that implements exponential backoff with random jitter.

---

## Technical Stack & Dependencies
This project is written in synchronous Python and avoids async complexity, Docker containers, or distributed caching.
- **gspread**: For interacting with the Google Sheets API.
- **google-auth**: For service account authentication.
- **python-dotenv**: For clean, environment-based configurations.
- **sqlite3**: Built-in SQLite database engine.

---

## Repository File Structure
```
sheet_to_sql_sync/
├── .env.example            # Environment configuration template
├── .env                    # Local environment settings (gitignored)
├── .gitignore              # Excludes credentials, database files, and caches
├── requirements.txt        # Simple dependencies (gspread, google-auth, python-dotenv)
├── README.md               # Honest story and guide of what this project is
├── demo_data/
│   └── candidates_demo.csv # Generated fake candidate data (~50 rows) for zero-config run
├── scripts/
│   └── generate_demo_csv.py# Generates candidates_demo.csv
└── src/
    ├── __init__.py
    ├── config.py           # Handles environment-specific credentials for LIVE/DEMO modes
    ├── sheets_client.py    # Fetches records (live Google Sheets vs. fallback CSV) with retry wrapper
    ├── database.py         # SQLite connection manager and upsert queries
    ├── sync_engine.py      # MD5 CDC engine, empty-row soft-delete, and sync statistics
    └── main.py             # Orchestrator running single executions or a scheduler loop
```

---

## Getting Started

### Prerequisites
- Python 3.8 or higher.
- `pip` package manager.

### 1. Installation
Clone the repository and install the required packages:
```bash
git clone https://github.com/anirbanfadikar/sheet_to_sql_sync.git
cd sheet_to_sql_sync
pip install -r requirements.txt
```

### 2. Run in Demo Mode (Zero Setup, 30 Seconds)
By default, the `.env` file is set to `APP_MODE=demo`. This reads candidates from the local `demo_data/candidates_demo.csv` file and writes to `candidates_demo.db`.

To run the sync once:
```bash
python -m src.main --once
```

Run again immediately, and watch the CDC engine skip 100% of the rows because no changes were made:
```bash
python -m src.main --once
```

To run the sync on a scheduler (every 5 minutes by default, configurable via `SYNC_INTERVAL_SECONDS`):
```bash
python -m src.main
```

---

## Live Mode Setup (Google Sheets API Integration)

To connect the sync engine to a real, live Google Sheet:

1. **Get Service Account Credentials**:
   - Go to the [Google Cloud Console](https://console.cloud.google.com/).
   - Enable the **Google Sheets API** and **Google Drive API**.
   - Create a Service Account and download the key file as a JSON file (e.g. `service_account.json`).
   - Move this file to the root of the project directory.

2. **Share Your Google Sheet**:
   - Open the target Google Sheet in your browser.
   - Click "Share" and invite the email address of the Service Account (found in `service_account.json` as `client_email`) with **Editor** permissions.

3. **Configure Environment Variables**:
   Edit your `.env` file to switch to `live` mode and add your sheet details:
   ```env
   APP_MODE=live
   LIVE_SERVICE_ACCOUNT_FILE=service_account.json
   LIVE_GOOGLE_SHEET_KEY=your_spreadsheet_key_from_url
   LIVE_GOOGLE_SHEET_TAB=Sheet1
   LIVE_DB_PATH=candidates_live.db
   SYNC_INTERVAL_SECONDS=300
   ```

4. **Execute**:
   Run the orchestrator:
   ```bash
   python -m src.main --once
   ```
   Now edit a cell in the Google Sheet in your browser, run it again, and you'll see exactly `1` row updated!
