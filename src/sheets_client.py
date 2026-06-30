import os
import csv
import time
import random
import logging
from typing import List, Dict, Any
import gspread
from google.oauth2.service_account import Credentials
from src.config import settings

logger = logging.getLogger("deltasync.sheets")

class GoogleSheetsClient:
    def __init__(self):
        self.client = None

    def _authorize(self):
        """Authorizes and initializes the gspread client."""
        if self.client:
            return True

        creds_file = settings.GOOGLE_SERVICE_ACCOUNT_FILE
        if not creds_file or not os.path.exists(creds_file):
            raise FileNotFoundError(
                f"Google service account file '{creds_file}' not found. "
                "Ensure it exists and is correctly configured in .env for live mode."
            )

        try:
            scopes = [
                "https://spreadsheets.google.com/feeds",
                "https://www.googleapis.com/auth/drive"
            ]
            credentials = Credentials.from_service_account_file(creds_file, scopes=scopes)
            self.client = gspread.authorize(credentials)
            logger.info("Successfully authorized Google Sheets client via Service Account.")
            return True
        except Exception as e:
            logger.error(f"Google Sheets authorization failed: {str(e)}")
            raise e

    def safe_api_call(self, func, *args, **kwargs):
        """
        Executes a Google Sheets API call with exponential backoff retries.
        Protects against HTTP 429 (quota exceeded) and HTTP 503 (service unavailable).
        """
        max_retries = 5
        backoff = 2.0
        
        for attempt in range(1, max_retries + 1):
            try:
                return func(*args, **kwargs)
            except gspread.exceptions.APIError as api_err:
                code = api_err.response.status_code
                if code in [429, 503] and attempt < max_retries:
                    wait_time = (backoff ** attempt) + random.uniform(0.1, 0.9)
                    logger.warning(
                        f"[Attempt {attempt}/{max_retries}] Google API status {code}. "
                        f"Retrying in {wait_time:.2f}s..."
                    )
                    time.sleep(wait_time)
                else:
                    raise api_err
            except Exception as e:
                # Catch-all for transient network timeouts/transports
                if attempt < max_retries:
                    wait_time = (backoff ** attempt) + random.uniform(0.1, 0.9)
                    logger.warning(
                        f"[Attempt {attempt}/{max_retries}] Network/API error: {str(e)}. "
                        f"Retrying in {wait_time:.2f}s..."
                    )
                    time.sleep(wait_time)
                else:
                    raise e

    def fetch_records(self) -> List[Dict[str, Any]]:
        """
        Fetches all candidate rows based on APP_MODE (live vs. demo).
        Returns a list of dictionaries with 1-based row_number (header row is row 1, data starts at row 2).
        """
        if settings.APP_MODE == "demo":
            return self._fetch_demo_records()
        
        # Live mode
        self._authorize()
        if not settings.GOOGLE_SHEET_KEY:
            raise ValueError("LIVE_GOOGLE_SHEET_KEY must be specified in .env when APP_MODE is 'live'")

        logger.info(f"Connecting to live Google Sheet Key: {settings.GOOGLE_SHEET_KEY} ...")
        
        # Open sheet and tab using safe retry wrapper
        sheet = self.safe_api_call(self.client.open_by_key, settings.GOOGLE_SHEET_KEY)
        worksheet = self.safe_api_call(sheet.worksheet, settings.GOOGLE_SHEET_TAB)
        
        # Read all rows in bulk to minimize API calls (crucial for rate limits)
        raw_rows = self.safe_api_call(worksheet.get_all_values)
        
        if not raw_rows:
            return []

        headers = [h.strip() for h in raw_rows[0]]
        records = []
        
        # Row 1 is header, data rows start at row_number = 2
        for idx, row in enumerate(raw_rows[1:], start=2):
            record = {"row_number": idx}
            for h_idx, h in enumerate(headers):
                val = row[h_idx] if h_idx < len(row) else ""
                record[h] = val.strip()
            records.append(record)

        logger.info(f"Successfully fetched {len(records)} records from live Google Sheet.")
        return records

    def _fetch_demo_records(self) -> List[Dict[str, Any]]:
        """Reads mock candidates from local demo_data/candidates_demo.csv."""
        csv_path = settings.CSV_PATH
        if not os.path.exists(csv_path):
            raise FileNotFoundError(
                f"Demo data CSV '{csv_path}' not found. "
                "Run 'python scripts/generate_demo_csv.py' to generate it."
            )

        logger.info(f"Reading mock candidates from local CSV: {csv_path}")
        records = []
        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.reader(f)
            headers = [h.strip() for h in next(reader)]
            # Header is row 1, data starts at row 2
            for idx, row in enumerate(reader, start=2):
                record = {"row_number": idx}
                for h_idx, h in enumerate(headers):
                    val = row[h_idx] if h_idx < len(row) else ""
                    record[h] = val.strip()
                records.append(record)
        
        logger.info(f"Loaded {len(records)} mock records from local CSV.")
        return records

sheets_client = GoogleSheetsClient()
