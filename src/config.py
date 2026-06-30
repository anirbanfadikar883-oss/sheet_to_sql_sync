import os
from dotenv import load_dotenv

# Load from .env file in the repository root
root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env_path = os.path.join(root_dir, ".env")
load_dotenv(env_path)

class Settings:
    def __init__(self):
        self.APP_MODE = os.getenv("APP_MODE", "demo").lower()
        self.SYNC_INTERVAL_SECONDS = int(os.getenv("SYNC_INTERVAL_SECONDS", 300))
        
        if self.APP_MODE == "live":
            self.GOOGLE_SERVICE_ACCOUNT_FILE = os.getenv("LIVE_SERVICE_ACCOUNT_FILE", "service_account.json")
            self.GOOGLE_SHEET_KEY = os.getenv("LIVE_GOOGLE_SHEET_KEY", "")
            self.GOOGLE_SHEET_TAB = os.getenv("LIVE_GOOGLE_SHEET_TAB", "Sheet1")
            self.DB_PATH = os.getenv("LIVE_DB_PATH", "candidates_live.db")
            self.CSV_PATH = None
        else:
            # Demo mode default
            self.DB_PATH = os.getenv("DEMO_DB_PATH", "candidates_demo.db")
            self.CSV_PATH = os.path.join(root_dir, "demo_data", "candidates_demo.csv")
            self.GOOGLE_SERVICE_ACCOUNT_FILE = None
            self.GOOGLE_SHEET_KEY = None
            self.GOOGLE_SHEET_TAB = None

settings = Settings()
