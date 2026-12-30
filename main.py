from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import json
import os

# Resolve private storage BEFORE importing scanner.
try:
    from android.storage import app_storage_path
    PRIVATE_DIR = Path(app_storage_path())
except ImportError:
    PRIVATE_DIR = Path.home() / ".ai_forex_scanner"

PRIVATE_DIR.mkdir(parents=True, exist_ok=True)
os.environ["ANDROID_PRIVATE"] = str(PRIVATE_DIR)

KEY_FILE = PRIVATE_DIR / "twelve_data_api_key.txt"

from config import APP_NAME, PAIRS, TIMEFRAMES
import scanner
from scanner import get_market_data_with_source, get_provider_diagnostics
from signals import analyze_market, confirm_scalping_signal
from signal_tracker import process_market, get_history, get_performance
from pdf_export import build_signal_history_pdf

BASE_DIR = Path(__file__).resolve().parent
HOST = "0.0.0.0"
PORT = int(os.environ.get("PORT", "5000"))


class ScannerHandler(BaseHTTPRequestHandler):

    def send_json(self, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path

        if path in ("/", "/index.html"):
            html = (BASE_DIR / "dashboard.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

        elif path == "/api/health":
            self.send_json({
                "status": "ok",
                "app": APP_NAME,
                "mode": "DEMO",
                "live_trading": "disabled",
                "strategy": "SCALPING_ONLY",
                "entry_timeframe": TIMEFRAMES["entry"],
                "trend_timeframe": TIMEFRAMES["trend"]
            })

        elif path == "/api/settings":
            self.send_json({
                "api_key_configured": bool(scanner.TWELVE_DATA_API_KEY)
            })

        elif path == "/api/providers":
            self.send_json({
                "configured": scanner.provider_configuration(),
                "note": "Key presence is not proof of provider access; successful data is confirmed during scanning."
            })

        elif path == "/api/provider-diagnostics":
            query = parse_qs(urlparse(self.path).query)
            pair = query.get("pair", ["EURUSD=X"])[0]
            if pair not in PAIRS:
                self.send_json({"error": "Invalid market pair."})
                return
            self.send_json({
                "pair": pair,
                "strategy": "SCALPING_ONLY",
                "timeframe": TIMEFRAMES["entry"],
                "providers": get_provider_diagnostics(pair, TIMEFRAMES["entry"])
            })

        elif path == "/api/signal-history":
            self.send_json({"signals": get_history()})

        elif path == "/api/signal-history.pdf":
            try:
                pdf_bytes = build_signal_history_pdf(get_history(limit=None))
                filename = "AI_Forex_Scanner_V2_Signal_History_" + __import__("datetime").datetime.now().strftime("%Y%m%d") + ".pdf"
                self.send_response(200)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
                self.send_header("Content-Length", str(len(pdf_bytes)))
                self.end_headers()
                self.wfile.write(pdf_bytes)
            except Exception as error:
                self.send_response(500)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(("Could not generate signal history PDF: " + str(error)).encode("utf-8"))

        elif path == "/api/performance":
            self.send_json(get_performance())

        elif path == "/api/self-test":
            from selftest import run_self_tests
            self.send_json(run_self_tests())

        elif path == "/api/scan":
            query = parse_qs(urlparse(self.path).query)
            requested = query.get("pairs", [])

            if not requested:
                self.send_json({"error": "Please select at least one market."})
                return

            selected = list(dict.fromkeys(
                pair for pair in requested[0].split(",")
                if pair in PAIRS
            ))

            if not selected:
                self.send_json({"error": "No valid markets selected."})
                return

            results = {}

            for pair in selected:
                candles, provider = get_market_data_with_source(
                    pair, interval=TIMEFRAMES["entry"], period=TIMEFRAMES["range"]
                )
                trend_candles, trend_provider = get_market_data_with_source(
                    pair, interval=TIMEFRAMES["trend"], period=TIMEFRAMES["range"]
                )

                if candles:
                    results[pair] = analyze_market(candles)
                    results[pair]["data_provider"] = provider
                    results[pair]["strategy"] = "SCALPING_ONLY"
                    results[pair]["entry_timeframe"] = TIMEFRAMES["entry"]
                    results[pair]["trend_timeframe"] = TIMEFRAMES["trend"]
                    if trend_candles:
                        trend_analysis = analyze_market(trend_candles)
                        results[pair] = confirm_scalping_signal(
                            results[pair], trend_analysis.get("trend", "UNKNOWN")
                        )
                        results[pair]["trend_data_provider"] = trend_provider
                    else:
                        results[pair] = confirm_scalping_signal(results[pair], None)
                        results[pair]["trend_data_provider"] = None
                    process_market(pair, candles, results[pair], provider)
                else:
                    results[pair] = {
                        "signal": "ERROR",
                        "reason": "Market data unavailable"
                    }

            self.send_json(results)

        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if urlparse(self.path).path != "/api/settings":
            self.send_response(404)
            self.end_headers()
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))

            if length <= 0 or length > 4096:
                self.send_json({"error": "Invalid request size."})
                return

            data = json.loads(self.rfile.read(length))
            api_key = data.get("api_key", "").strip()

            if not api_key:
                self.send_json({"error": "API key cannot be empty."})
                return

            KEY_FILE.write_text(api_key, encoding="utf-8")
            try:
                KEY_FILE.chmod(0o600)
            except OSError:
                pass

            scanner.TWELVE_DATA_API_KEY = api_key

            self.send_json({
                "status": "saved",
                "api_key_configured": True
            })

        except (ValueError, TypeError, json.JSONDecodeError):
            self.send_json({"error": "Invalid settings data."})
        except OSError:
            self.send_json({"error": "Could not save API key."})


if __name__ == "__main__":
    server = HTTPServer((HOST, PORT), ScannerHandler)
    print(f"{APP_NAME} Android server running on port {PORT}")
    server.serve_forever()
