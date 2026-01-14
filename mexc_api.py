import requests
import time
import logging
from typing import Dict, Optional
import config

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MexcClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        })

    def get_spot_tickers(self) -> Dict[str, Dict[str, float]]:
        """
        Fetches best bid/ask for all spot pairs.
        Returns: {'BTCUSDT': {'bid': 90000, 'ask': 90100}, ...}
        """
        try:
            # bookTicker is faster and lighter than full orderbook
            url = "https://api.mexc.com/api/v3/ticker/bookTicker"
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            tickers = {}
            for item in data:
                symbol = item['symbol']
                if symbol.endswith('USDT'):
                    try:
                        bid = item.get('bidPrice')
                        ask = item.get('askPrice')
                        
                        # Skip if bid/ask is None or empty
                        if not bid or not ask:
                            continue
                            
                        tickers[symbol] = {
                            'bid': float(bid),
                            'ask': float(ask)
                        }
                    except (ValueError, KeyError):
                        continue
            return tickers
        except Exception as e:
            logger.error(f"Error fetching spot tickers: {e}")
            return {}

    def get_futures_tickers(self) -> Dict[str, Dict[str, float]]:
        """
        Fetches best bid/ask for all futures.
        Returns: {'BTC_USDT': {'bid': 90100, 'ask': 90200}, ...}
        """
        try:
            response = self.session.get(config.MEXC_FUTURES_URL, timeout=10)
            response.raise_for_status()
            data = response.json()
            
            tickers = {}
            if 'data' in data:
                for item in data['data']:
                    symbol = item['symbol']
                    if symbol.endswith('_USDT'):
                        try:
                            # Use bid1 and ask1 from ticker data
                            tickers[symbol] = {
                                'bid': float(item.get('bid1', 0)),
                                'ask': float(item.get('ask1', 0))
                            }
                        except (ValueError, KeyError):
                            continue
            return tickers
        except Exception as e:
            logger.error(f"Error fetching futures tickers: {e}")
            return {}

    def normalize_symbol(self, symbol: str, is_futures: bool = False) -> str:
        """
        Normalizes symbol to base asset name.
        BTCUSDT -> BTC
        BTC_USDT -> BTC
        """
        if is_futures:
            return symbol.replace('_USDT', '')
        else:
            return symbol.replace('USDT', '')

if __name__ == "__main__":
    # Test the client
    client = MexcClient()
    
    print("Fetching Spot Prices...")
    spot = client.get_spot_prices()
    print(f"Got {len(spot)} spot pairs.")
    if spot:
        print(f"Sample Spot (BTCUSDT): {spot.get('BTCUSDT')}")

    print("\nFetching Futures Prices...")
    futures = client.get_futures_prices()
    print(f"Got {len(futures)} futures pairs.")
    if futures:
        print(f"Sample Futures (BTC_USDT): {futures.get('BTC_USDT')}")
