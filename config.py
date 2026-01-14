import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Telegram Settings
# Link: https://t.me/c/3582014728/1457/1458
TELEGRAM_BOT_TOKEN = "8509990023:AAFJdBleeaJcj-2MuQa6OrmoXxb1VN9a3S4"
TELEGRAM_CHAT_ID = "-1003582014728"  # Added -100 prefix for supergroup
TELEGRAM_TOPIC_ID = 1457           # Message Thread ID from the link

# Spread Settings
MIN_SPREAD_PERCENT = 8.0  # Minimum spread percentage to trigger alert
MAX_SPREAD_PERCENT = 50.0  # Maximum spread percentage (safety filter for ticker mismatches)
SCAN_INTERVAL = 10        # Seconds between scans

# Exchange Settings
EXCLUDED_PAIRS = [
    "USDCUSDT", "USDPUSDT", "TUSDUSDT", "BUSDUSDT", "DAIUSDT", "FDUSDUSDT",
    "EURUSDT", "GBPUSDT", "JPYUSDT"
]

# API Endpoints
MEXC_SPOT_URL = "https://api.mexc.com/api/v3/ticker/price"
MEXC_FUTURES_URL = "https://contract.mexc.com/api/v1/contract/ticker"
