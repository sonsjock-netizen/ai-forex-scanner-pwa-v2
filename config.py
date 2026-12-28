APP_NAME = "AI Forex Scalping Scanner"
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

# V2 is scalping-only: no day-trading or swing-trading mode.
TIMEFRAMES = {
    "entry": "5m",
    "trend": "15m",
    "range": "5d",
}
