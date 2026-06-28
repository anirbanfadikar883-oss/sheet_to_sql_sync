import os
import csv
import time
import logging
import asyncio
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
        if not os.path.exists(creds_file):
            logger.warning(f"Google service account file '{creds_file}' not found. Falling back to Mock Sheets mode.")
            return False

        try:
            scopes = [
                "https://spreadsheets.google.com/feeds",
                "https://www.googleapis.com/auth/drive"
            ]
            credentials = Credentials.from_service_account_file(creds_file, scopes=scopes)
            self.client = gspread.authorize(credentials)
            logger.info("Successfully authorized Google Sheets client.")
            return True
        except Exception as e:
            logger.error(f"Google Sheets authorization failed: {str(e)}")
            return False

    async def safe_api_call(self, func, *args, **kwargs):
        """
        Executes a Google Sheets API call with exponential backoff retries.
        Protects against HTTP 429 (quota exceeded) and HTTP 503 (service unavailable).
        """
        max_retries = 5
        backoff = 2.0
        
        for attempt in range(1, max_retries + 1):
            try:
                # Since gspread calls are blocking sync operations, run in thread executor if using asyncio
                loop = asyncio.get_event_loop()
                return await loop.run_in_executor(None, lambda: func(*args, **kwargs))
            except gspread.exceptions.APIError as api_err:
                code = api_err.response.status_code
                if code in [429, 503] and attempt < max_retries:
                    wait_time = backoff ** attempt + (time.time() % 1)
                    logger.warning(f"[Attempt {attempt}/{max_retries}] API status {code}. Retrying in {wait_time:.2f}s...")
                    await asyncio.sleep(wait_time)
                else:
                    raise api_err
            except Exception as e:
                # Catch-all for transient network timeouts/transports
                if attempt < max_retries:
                    wait_time = backoff ** attempt
                    logger.warning(f"[Attempt {attempt}/{max_retries}] Network error: {str(e)}. Retrying in {wait_time:.2f}s...")
                    await asyncio.sleep(wait_time)
                else:
                    raise e

    async def fetch_records(self) -> List[Dict[str, Any]]:
        """
        Fetches all candidate rows. 
        Returns a list of candidate dictionaries containing their spreadsheet 'row_number'.
        """
        # If USE_MOCK_SHEETS is enabled, or authorization fails, use local CSV reader
        if settings.USE_MOCK_SHEETS or not self._authorize():
            return await self._fetch_mock_records()

        logger.info(f"Connecting to live Google Sheet: {settings.GOOGLE_SHEET_KEY} ...")
        try:
            # 1. Open sheet and tab
            sheet = await self.safe_api_call(self.client.open_by_key, settings.GOOGLE_SHEET_KEY)
            worksheet = await self.safe_api_call(sheet.worksheet, settings.GOOGLE_SHEET_TAB)
            
            # 2. Read all values in bulk (rows as lists of cell values)
            raw_rows = await self.safe_api_call(worksheet.get_all_values)
            
            if not raw_rows:
                return []

            headers = raw_rows[0]
            records = []
            
            # Row 1 is headers, so row numbers start at 2
            for idx, row in enumerate(raw_rows[1:], start=2):
                record = {"row_number": idx}
                for h_idx, h in enumerate(headers):
                    val = row[h_idx] if h_idx < len(row) else ""
                    record[h.strip()] = val.strip()
                records.append(record)

            logger.info(f"Successfully fetched {len(records)} records from Google Sheets.")
            return records

        except Exception as e:
            logger.error(f"Failed to fetch live Google Sheets data: {str(e)}. Falling back to local CSV mock...")
            return await self._fetch_mock_records()

    async def _fetch_mock_records(self) -> List[Dict[str, Any]]:
        """Fallback local CSV mock reader."""
        csv_filename = "candidates_dummy.csv"
        csv_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), csv_filename)

        if not os.path.exists(csv_path):
            logger.info("CSV mock data file not found. Auto-generating 10,000 mock rows...")
            from scripts.generate_dummy_csv import generate_csv
            # Generate the CSV inline
            generate_csv(csv_path, num_rows=10000)

        logger.info(f"Reading mock candidates from local CSV file '{csv_filename}'...")
        records = []
        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.reader(f)
            headers = next(reader)
            # Row 1 is header, data rows start at 2
            for idx, row in enumerate(reader, start=2):
                record = {"row_number": idx}
                for h_idx, h in enumerate(headers):
                    val = row[h_idx] if h_idx < len(row) else ""
                    record[h] = val
                records.append(record)
        
        logger.info(f"Loaded {len(records)} mock records from '{csv_filename}'.")
        return records

sheets_client = GoogleSheetsClient()
