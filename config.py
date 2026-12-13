APP_NAME = "AI Forex Trading Scanner"
HOST = "127.0.0.1"
PORT = 8010

PAIRS = [
    "EURUSD=X",
    "GBPUSD=X",
    "USDJPY=X",
    "AUDUSD=X",
    "USDCAD=X",
    "USDCHF=X",
    "NZDUSD=X",
    "XAUUSD=X",
]

TIMEFRAMES = {
    "scalping": {
        "entry": "5m",
        "trend": "15m",
        "range": "5d",
    },
    "day_trading": {
        "entry": "15m",
        "trend": "1h",
        "range": "1mo",
    },
}
