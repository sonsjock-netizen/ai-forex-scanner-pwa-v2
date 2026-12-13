import os
import requests
from datetime import datetime, timezone
PRIVATE_DIR = os.environ.get("ANDROID_PRIVATE", os.path.expanduser("~"))
KEY_FILE = os.path.join(PRIVATE_DIR, "twelve_data_api_key.txt")

try:
    with open(KEY_FILE, "r", encoding="utf-8") as key_file:
        PRIVATE_API_KEY = key_file.read().strip()
except (OSError, IOError):
    PRIVATE_API_KEY = ""

TWELVE_DATA_API_KEY = os.getenv("TWELVE_DATA_API_KEY") or PRIVATE_API_KEY

TWELVE_DATA_URL = "https://api.twelvedata.com/time_series"
YAHOO_BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"

PAIR_MAP = {
    "EURUSD=X": "EUR/USD",
    "GBPUSD=X": "GBP/USD",
    "USDJPY=X": "USD/JPY",
    "AUDUSD=X": "AUD/USD",
    "USDCAD=X": "USD/CAD",
    "USDCHF=X": "USD/CHF",
    "NZDUSD=X": "NZD/USD",
    "XAUUSD=X": "XAU/USD",
}

INTERVAL_MAP = {
    "5m": "5min",
    "15m": "15min",
    "1h": "1h",
}


def get_twelve_data(pair, interval="5m", outputsize=100):
    if not TWELVE_DATA_API_KEY:
        return None

    symbol = PAIR_MAP.get(pair)

    if not symbol:
        return None

    params = {
        "symbol": symbol,
        "interval": INTERVAL_MAP.get(interval, "5min"),
        "outputsize": outputsize,
        "apikey": TWELVE_DATA_API_KEY,
        "timezone": "UTC",
    }

    try:
        response = requests.get(
            TWELVE_DATA_URL,
            params=params,
            timeout=20
        )
        response.raise_for_status()

        data = response.json()

        if "values" not in data:
            print(f"Twelve Data unavailable for {pair}: {data.get('message', 'Unknown error')}")
            return None

        candles = []

        for item in reversed(data["values"]):
            candles.append({
                "time": item["datetime"],
                "open": float(item["open"]),
                "high": float(item["high"]),
                "low": float(item["low"]),
                "close": float(item["close"]),
                "volume": None,
            })

        return candles

    except Exception as error:
        print(f"Twelve Data request failed for {pair}: {type(error).__name__}")
        return None


def get_yahoo_data(pair, interval="5m", period="5d"):
    url = YAHOO_BASE_URL + pair

    params = {
        "interval": interval,
        "range": period,
    }

    headers = {
        "User-Agent": "Mozilla/5.0"
    }

    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=20
        )

        response.raise_for_status()
        result = response.json()["chart"]["result"]

        if not result:
            return None

        chart = result[0]
        timestamps = chart.get("timestamp", [])
        quotes = chart["indicators"]["quote"][0]

        candles = []

        for i, timestamp in enumerate(timestamps):
            close = quotes["close"][i]

            if close is None:
                continue

            candles.append({
                "time": datetime.fromtimestamp(
                    timestamp, timezone.utc
                ).isoformat(),
                "open": quotes["open"][i],
                "high": quotes["high"][i],
                "low": quotes["low"][i],
                "close": close,
                "volume": quotes.get(
                    "volume", [None] * len(timestamps)
                )[i],
            })

        return candles

    except Exception as error:
        print(f"Yahoo Finance error for {pair}: {error}")
        return None


def get_market_data(pair, interval="5m", period="5d"):
    if pair in PAIR_MAP:
        candles = get_twelve_data(pair, interval)

        if candles:
            print(f"{pair}: Twelve Data")
            return candles

        print(f"{pair}: Switching to Yahoo Finance fallback")

    candles = get_yahoo_data(pair, interval, period)

    if candles:
        print(f"{pair}: Yahoo Finance")

    return candles


if __name__ == "__main__":
    pairs = list(PAIR_MAP.keys())

    for pair in pairs:
        candles = get_market_data(pair)

        if candles:
            print(f"\n{pair}")
            print("Candles received:", len(candles))
            print("Latest candle:", candles[-1])
        else:
            print(f"\n{pair}: No market data received")
