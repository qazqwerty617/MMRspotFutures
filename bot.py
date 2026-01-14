import time
import logging
import traceback
import os
import requests
from typing import Dict, Set

import config
from mexc_api import MexcClient
from telegram_utils import send_telegram_message

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class SpreadBot:
    def __init__(self):
        self.api = MexcClient()
        self.last_alert_time: Dict[str, float] = {}   # symbol -> timestamp
        self.last_alert_spread: Dict[str, float] = {} # symbol -> spread percent
        self.ALERT_COOLDOWN = 3600  # 1 hour cooldown per symbol
        self.SPREAD_CHANGE_THRESHOLD = 5.0 # Re-alert if spread changes by 5%
        
        self.blacklist: Set[str] = set()
        self.load_blacklist()
        self.last_update_id = 0

    def load_blacklist(self):
        try:
            if os.path.exists("blacklist.txt"):
                with open("blacklist.txt", "r") as f:
                    self.blacklist = set(line.strip() for line in f if line.strip())
                logger.info(f"Loaded {len(self.blacklist)} blocked pairs.")
        except Exception as e:
            logger.error(f"Error loading blacklist: {e}")

    def save_blacklist(self):
        try:
            with open("blacklist.txt", "w") as f:
                for symbol in sorted(self.blacklist):
                    f.write(f"{symbol}\n")
        except Exception as e:
            logger.error(f"Error saving blacklist: {e}")

    def normalize_symbol(self, symbol: str) -> str:
        """Standardize symbol names for comparison."""
        return symbol.replace("_", "").replace("USDT", "")

    def run(self):
        logger.info("Starting MEXC Spread Bot...")
        if config.TELEGRAM_BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
            logger.warning("⚠️ Telegram config is missing! Check config.py")

        while True:
            try:
                self.check_commands()
                self.scan_market()
            except Exception as e:
                logger.error(f"Error in main loop: {e}")
                logger.error(traceback.format_exc())
            
            time.sleep(config.SCAN_INTERVAL)

    def check_commands(self):
        """Polls for new commands from Telegram."""
        if not config.TELEGRAM_BOT_TOKEN:
            return

        url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/getUpdates"
        params = {
            "offset": self.last_update_id + 1,
            "timeout": 1,
            "allowed_updates": ["message"]
        }
        
        try:
            response = requests.get(url, params=params, timeout=5)
            data = response.json()
            
            if not data.get("ok"):
                return

            for result in data.get("result", []):
                self.last_update_id = result["update_id"]
                
                if "message" not in result:
                    continue
                    
                message = result["message"]
                text = message.get("text", "").strip()
                
                # Check for commands
                if text.startswith("/block"):
                    parts = text.split()
                    if len(parts) > 1:
                        symbol = parts[1].upper().replace("USDT", "")
                        self.blacklist.add(symbol)
                        self.save_blacklist()
                        send_telegram_message(f"🚫 <b>{symbol}</b> added to blacklist.")
                        logger.info(f"Blocked {symbol}")
                
                elif text.startswith("/unblock"):
                    parts = text.split()
                    if len(parts) > 1:
                        symbol = parts[1].upper().replace("USDT", "")
                        if symbol in self.blacklist:
                            self.blacklist.remove(symbol)
                            self.save_blacklist()
                            send_telegram_message(f"✅ <b>{symbol}</b> removed from blacklist.")
                            logger.info(f"Unblocked {symbol}")
                            
                elif text.startswith("/list"):
                    if self.blacklist:
                        msg = "📋 <b>Blacklist:</b>\n" + "\n".join(sorted(self.blacklist))
                    else:
                        msg = "📋 Blacklist is empty."
                    send_telegram_message(msg)

        except Exception as e:
            # Don't spam errors if network is down
            pass

    def scan_market(self):
        # 1. Fetch Tickers (Orderbook based)
        logger.info("Fetching market data...")
        spot_data = self.api.get_spot_tickers()
        futures_data = self.api.get_futures_tickers()
        
        if not spot_data or not futures_data:
            logger.warning("Failed to retrieve data. Retrying next cycle.")
            return

        logger.info(f"Analyzed {len(spot_data)} Spot pairs and {len(futures_data)} Futures pairs.")

        # 2. Compare
        detected_spreads = []

        for f_symbol, f_ticker in futures_data.items():
            # Futures symbol: BTC_USDT
            base_coin = self.api.normalize_symbol(f_symbol, is_futures=True)
            spot_symbol = f"{base_coin}USDT"
            
            # Check dynamic blacklist
            if base_coin in self.blacklist:
                continue
            
            if spot_symbol not in spot_data:
                continue

            # Check config blacklist
            if spot_symbol in config.EXCLUDED_PAIRS:
                continue

            s_ticker = spot_data[spot_symbol]
            
            # --- Spread Calculation V2 (Orderbook) ---
            # Scenario A: Premium (Futures > Spot). We Short Future (Sell at Bid), Long Spot (Buy at Ask)
            # Spread = (Futures_Bid - Spot_Ask) / Spot_Ask
            
            # Scenario B: Discount (Spot > Futures). We Short Spot (Sell at Bid), Long Future (Buy at Ask)
            # Spread = (Spot_Bid - Futures_Ask) / Spot_Bid
            
            f_bid = f_ticker['bid']
            f_ask = f_ticker['ask']
            s_bid = s_ticker['bid']
            s_ask = s_ticker['ask']

            if s_ask == 0 or s_bid == 0 or f_ask == 0 or f_bid == 0:
                continue

            # Calculate both spreads
            spread_premium = ((f_bid - s_ask) / s_ask) * 100
            spread_discount = ((s_bid - f_ask) / s_bid) * 100

            # We care about the magnitude
            final_spread = 0.0
            
            if spread_premium > config.MIN_SPREAD_PERCENT:
                final_spread = spread_premium
            elif spread_discount > config.MIN_SPREAD_PERCENT:
                # Store as negative to indicate discount direction
                final_spread = -spread_discount

            if abs(final_spread) >= config.MIN_SPREAD_PERCENT:
                # Safety Check: If spread is too huge, it's likely different coins (Ticker collision)
                if abs(final_spread) > config.MAX_SPREAD_PERCENT:
                    logger.warning(f"Ignored {base_coin}: Spread {final_spread:.2f}% too high (likely mismatch).")
                    continue

                if self.should_alert(base_coin, final_spread):
                    detected_spreads.append({
                        "symbol": base_coin,
                        "spread": final_spread,
                         # For display, show the relevant prices
                        "futures_price": f_bid if final_spread > 0 else f_ask,
                        "spot_price": s_ask if final_spread > 0 else s_bid
                    })
                    self.last_alert_time[base_coin] = time.time()
                    self.last_alert_spread[base_coin] = final_spread

        # 3. Notify
        if detected_spreads:
            logger.info(f"Found {len(detected_spreads)} opportunities!")
            for item in detected_spreads:
                self.send_alert(item)
        else:
            logger.info("No significant spreads found.")

    def should_alert(self, symbol: str, current_spread: float) -> bool:
        now = time.time()
        last_time = self.last_alert_time.get(symbol, 0)
        last_spread = self.last_alert_spread.get(symbol, 0)

        # 1. Time Cooldown check
        time_elapsed = now - last_time
        if time_elapsed > self.ALERT_COOLDOWN:
            return True

        # 2. Spread Change check
        # If spread changed by more than 5% (e.g. 10% -> 15%), alert again
        spread_diff = abs(current_spread - last_spread)
        if spread_diff >= self.SPREAD_CHANGE_THRESHOLD:
            logger.info(f"{symbol}: Spread changed by {spread_diff:.2f}% (from {last_spread:.2f}% to {current_spread:.2f}%) - Re-alerting!")
            return True

        return False

    def send_alert(self, item):
        symbol = item['symbol']
        spread = item['spread']
        
        if spread > 0:
            emoji = "🟢" 
            # Premium: Futures Bid > Spot Ask
        else:
            emoji = "🔴" 
            # Discount: Spot Bid > Futures Ask
            
        # Format message
        # UUSDT
        # 🟢 13.3%
        # Futures  $0.0029
        # Spot $0.0033
        
        msg = (
            f"<b>{symbol}USDT</b>\n"
            f"{emoji} <b>{abs(spread):.2f}%</b>\n"
            f"Futures  ${item['futures_price']}\n"
            f"Spot ${item['spot_price']}"
        )
        
        # Create Inline Keyboard with App Links
        # Note: mexc:// scheme is used to try opening the app directly
        reply_markup = {
            "inline_keyboard": [
                [
                    {
                        "text": "📱 SPOT",
                        "url": f"mexc://exchange/{symbol}_USDT"
                    },
                    {
                        "text": "📱 FUTURES",
                        "url": f"mexc://futures/detail/{symbol}_USDT" 
                    }
                ],
                [
                    {
                        "text": "🌐 Web Spot",
                        "url": f"https://www.mexc.com/exchange/{symbol}_USDT"
                    }
                ]
            ]
        }
        
        send_telegram_message(msg, reply_markup=reply_markup)
        logger.info(f"Sent alert for {symbol} ({spread:.2f}%)")

if __name__ == "__main__":
    bot = SpreadBot()
    bot.run()
