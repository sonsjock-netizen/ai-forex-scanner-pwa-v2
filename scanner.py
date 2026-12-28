import os
import requests
from datetime import datetime, timezone, timedelta

PRIVATE_DIR = os.environ.get("ANDROID_PRIVATE", os.path.expanduser("~"))
KEY_FILE = os.path.join(PRIVATE_DIR, "twelve_data_api_key.txt")
try:
    with open(KEY_FILE, "r", encoding="utf-8") as key_file:
        PRIVATE_API_KEY = key_file.read().strip()
except OSError:
    PRIVATE_API_KEY = ""

TWELVE_DATA_API_KEY = os.getenv("TWELVE_DATA_API_KEY") or PRIVATE_API_KEY
ALPHA_VANTAGE_API_KEY = os.getenv("ALPHA_VANTAGE_API_KEY", "").strip()
FINNHUB_API_KEY = os.getenv("FINNHUB_API_KEY", "").strip()

TWELVE_DATA_URL = "https://api.twelvedata.com/time_series"
ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"
FINNHUB_URL = "https://finnhub.io/api/v1/forex/candle"
YAHOO_BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"

PAIR_MAP = {
    "EURUSD=X": "EUR/USD", "GBPUSD=X": "GBP/USD", "USDJPY=X": "USD/JPY",
    "AUDUSD=X": "AUD/USD", "USDCAD=X": "USD/CAD", "USDCHF=X": "USD/CHF",
    "NZDUSD=X": "NZD/USD", "XAUUSD=X": "XAU/USD",
}
FX_PARTS = {p: (s.split("/")[0], s.split("/")[1]) for p, s in PAIR_MAP.items() if p != "XAUUSD=X"}
FINNHUB_SYMBOLS = {p: "OANDA:" + c[0] + "_" + c[1] for p, c in FX_PARTS.items()}
INTERVAL_MAP = {"5m": "5min", "15m": "15min", "1h": "1h"}
FINNHUB_RESOLUTION = {"5m": "5", "15m": "15", "1h": "60"}


def provider_configuration():
    return {"twelve_data": bool(TWELVE_DATA_API_KEY),
            "alpha_vantage": bool(ALPHA_VANTAGE_API_KEY),
            "finnhub": bool(FINNHUB_API_KEY), "yahoo_finance": True}


def _normalise_values(values):
    candles = []
    for item in reversed(values or []):
        try:
            candles.append({"time": item["datetime"], "open": float(item["open"]),
                            "high": float(item["high"]), "low": float(item["low"]),
                            "close": float(item["close"]), "volume": None})
        except (KeyError, TypeError, ValueError):
            continue
    return candles or None


def get_twelve_data(pair, interval="5m", outputsize=100):
    symbol = PAIR_MAP.get(pair)
    if not TWELVE_DATA_API_KEY or not symbol:
        return None
    params = {"symbol": symbol, "interval": INTERVAL_MAP.get(interval, "5min"),
              "outputsize": outputsize, "apikey": TWELVE_DATA_API_KEY, "timezone": "UTC"}
    try:
        response = requests.get(TWELVE_DATA_URL, params=params, timeout=20)
        response.raise_for_status()
        data = response.json()
        if "values" not in data:
            print("Twelve Data unavailable for {}: {}".format(pair, data.get("message", "No values")))
            return None
        return _normalise_values(data["values"])
    except Exception as error:
        print("Twelve Data request failed for {}: {}".format(pair, type(error).__name__))
        return None


def get_alpha_vantage_data(pair, interval="5m"):
    currencies = FX_PARTS.get(pair)
    if not ALPHA_VANTAGE_API_KEY or not currencies:
        return None
    params = {"function": "FX_INTRADAY", "from_symbol": currencies[0],
              "to_symbol": currencies[1], "interval": INTERVAL_MAP.get(interval, "5min"),
              "outputsize": "compact", "apikey": ALPHA_VANTAGE_API_KEY}
    try:
        response = requests.get(ALPHA_VANTAGE_URL, params=params, timeout=20)
        response.raise_for_status()
        data = response.json()
        series_key = next((key for key in data if "Time Series FX" in key), None)
        if not series_key:
            provider_message = (data.get("Note") or data.get("Information") or
                                data.get("Error Message") or "No FX intraday series returned")
            print("Alpha Vantage unavailable for {}: {}".format(pair, provider_message))
            return None
        values = []
        for stamp, item in data[series_key].items():
            values.append({"datetime": stamp, "open": item.get("1. open"),
                           "high": item.get("2. high"), "low": item.get("3. low"),
                           "close": item.get("4. close")})
        return _normalise_values(values)
    except Exception as error:
        print("Alpha Vantage request failed for {}: {}".format(pair, type(error).__name__))
        return None


def get_finnhub_data(pair, interval="5m", lookback_days=5):
    symbol = FINNHUB_SYMBOLS.get(pair)
    resolution = FINNHUB_RESOLUTION.get(interval)
    if not FINNHUB_API_KEY or not symbol or not resolution:
        return None
    now = datetime.now(timezone.utc)
    params = {"symbol": symbol, "resolution": resolution,
              "from": int((now - timedelta(days=lookback_days)).timestamp()),
              "to": int(now.timestamp())}
    try:
        response = requests.get(FINNHUB_URL, params=params,
                                headers={"X-Finnhub-Token": FINNHUB_API_KEY}, timeout=20)
        response.raise_for_status()
        data = response.json()
        if data.get("s") != "ok" or not data.get("t"):
            print("Finnhub unavailable for {}: {}. Check API key validity and plan access for Forex candles.".format(
                pair, data.get("s", "No candle data")))
            return None
        candles = []
        for i, stamp in enumerate(data["t"]):
            try:
                candles.append({"time": datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
                                "open": float(data["o"][i]), "high": float(data["h"][i]),
                                "low": float(data["l"][i]), "close": float(data["c"][i]),
                                "volume": data.get("v", [None] * len(data["t"]))[i]})
            except (IndexError, TypeError, ValueError):
                continue
        return candles or None
    except Exception as error:
        print("Finnhub request failed for {}: {}".format(pair, type(error).__name__))
        return None


def get_yahoo_data(pair, interval="5m", period="5d"):
    try:
        response = requests.get(YAHOO_BASE_URL + pair,
                                params={"interval": interval, "range": period},
                                headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        response.raise_for_status()
        results = response.json().get("chart", {}).get("result")
        if not results:
            return None
        chart = results[0]
        timestamps = chart.get("timestamp", [])
        quotes = chart.get("indicators", {}).get("quote", [{}])[0]
        candles = []
        for i, stamp in enumerate(timestamps):
            try:
                close = quotes["close"][i]
                if close is None:
                    continue
                candles.append({"time": datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
                                "open": quotes["open"][i], "high": quotes["high"][i],
                                "low": quotes["low"][i], "close": close,
                                "volume": quotes.get("volume", [None] * len(timestamps))[i]})
            except (KeyError, IndexError, TypeError):
                continue
        return candles or None
    except Exception as error:
        print("Yahoo Finance request failed for {}: {}".format(pair, type(error).__name__))
        return None


def get_market_data_with_source(pair, interval="5m", period="5d"):
    providers = [
        ("Twelve Data", lambda: get_twelve_data(pair, interval)),
        ("Alpha Vantage", lambda: get_alpha_vantage_data(pair, interval)),
        ("Finnhub", lambda: get_finnhub_data(pair, interval)),
        ("Yahoo Finance", lambda: get_yahoo_data(pair, interval, period)),
    ]
    for name, fetch in providers:
        candles = fetch()
        if candles:
            print("{}: market data supplied by {}".format(pair, name))
            return candles, name
    print("{}: no provider returned usable candles".format(pair))
    return None, None


def get_provider_diagnostics(pair, interval="5m", period="5d"):
    """Test each provider independently; never stop after the first success."""
    providers = [
        ("Twelve Data", "twelve_data", lambda: get_twelve_data(pair, interval)),
        ("Alpha Vantage", "alpha_vantage", lambda: get_alpha_vantage_data(pair, interval)),
        ("Finnhub", "finnhub", lambda: get_finnhub_data(pair, interval)),
        ("Yahoo Finance", "yahoo_finance", lambda: get_yahoo_data(pair, interval, period)),
    ]
    results = []
    for name, key, fetch in providers:
        if key == "alpha_vantage" and pair not in FX_PARTS:
            results.append({"provider": name, "status": "UNSUPPORTED",
                            "candles": 0, "detail": "This provider adapter currently supports FX pairs only."})
            continue
        if key == "finnhub" and pair not in FINNHUB_SYMBOLS:
            results.append({"provider": name, "status": "UNSUPPORTED",
                            "candles": 0, "detail": "This provider adapter currently supports FX pairs only."})
            continue
        try:
            candles = fetch()
            if candles:
                results.append({"provider": name, "status": "SUCCESS",
                                "candles": len(candles), "detail": "Usable candles received."})
            else:
                if key == "alpha_vantage" and ALPHA_VANTAGE_API_KEY:
                    results.append({"provider": name, "status": "PLAN_RESTRICTED",
                                    "candles": 0, "detail": "Your key is present, but Alpha Vantage FX_INTRADAY (5m/15m) is a premium endpoint. Free accounts cannot use it for this scalping feed. Keep Twelve Data/Yahoo as active sources."})
                elif key == "finnhub" and FINNHUB_API_KEY:
                    results.append({"provider": name, "status": "CHECK_PLAN",
                                    "candles": 0, "detail": "Your key is present, but Finnhub returned no Forex candles. This can indicate free-plan entitlement limits, an unsupported OANDA symbol, or account/key restrictions. Verify Forex candle access in your Finnhub dashboard."})
                else:
                    results.append({"provider": name, "status": "FAILED",
                                    "candles": 0, "detail": "No usable candles returned. Check API key, provider access, limits, symbol and timeframe."})
        except Exception as error:
            results.append({"provider": name, "status": "FAILED",
                            "candles": 0, "detail": type(error).__name__})
    return results


def get_market_data(pair, interval="5m", period="5d"):
    candles, _ = get_market_data_with_source(pair, interval, period)
    return candles


if __name__ == "__main__":
    for pair in PAIR_MAP:
        candles, source = get_market_data_with_source(pair)
        print("{}: {} candles from {}".format(pair, len(candles), source) if candles
              else "{}: No market data received".format(pair))
