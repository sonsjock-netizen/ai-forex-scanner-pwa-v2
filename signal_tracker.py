"""Persistent DEMO-only tracking of generated scalping signals."""
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

def _database_path(db_path=None):
    if db_path:
        path = Path(db_path)
    else:
        base = (os.environ.get("AI_SCANNER_DATA_DIR")
                or os.environ.get("ANDROID_PRIVATE")
                or str(Path.home() / ".ai_forex_scanner"))
        directory = Path(base)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "signal_history.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path

def _connect(db_path=None):
    connection = sqlite3.connect(str(_database_path(db_path)))
    connection.row_factory = sqlite3.Row
    connection.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pair TEXT NOT NULL, direction TEXT NOT NULL, entry_time TEXT NOT NULL,
            created_at TEXT NOT NULL, entry_price REAL NOT NULL, stop_loss REAL NOT NULL,
            tp1 REAL NOT NULL, tp2 REAL NOT NULL, tp3 REAL NOT NULL,
            confidence INTEGER, provider TEXT, status TEXT NOT NULL DEFAULT 'OPEN',
            outcome TEXT, exit_price REAL, closed_at TEXT,
            UNIQUE(pair, entry_time)
        )
    """)
    connection.commit()
    return connection

def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None

def _evaluate_candle(row, candle):
    try:
        high, low = float(candle["high"]), float(candle["low"])
        if row["direction"] == "BUY":
            stop_hit = low <= row["stop_loss"]
            targets = [n for n, target in ((1, row["tp1"]), (2, row["tp2"]), (3, row["tp3"])) if high >= target]
        else:
            stop_hit = high >= row["stop_loss"]
            targets = [n for n, target in ((1, row["tp1"]), (2, row["tp2"]), (3, row["tp3"])) if low <= target]
        # If SL and a target occur in the same candle, count the result conservatively as SL.
        if stop_hit:
            return ("STOP_LOSS", row["stop_loss"])
        if targets:
            level = max(targets)
            return ("TP{}_HIT".format(level), row["tp{}".format(level)])
    except (KeyError, TypeError, ValueError):
        return None
    return None

def process_market(pair, candles, signal_data, provider=None, db_path=None):
    connection = _connect(db_path)
    try:
        rows = connection.execute("SELECT * FROM signals WHERE pair=? AND status='OPEN' ORDER BY id", (pair,)).fetchall()
        parsed_candles = [(c, _parse_time(c.get("time"))) for c in (candles or [])]
        for row in rows:
            entry_time = _parse_time(row["entry_time"])
            for candle, candle_time in parsed_candles:
                if not entry_time or not candle_time or candle_time <= entry_time:
                    continue
                result = _evaluate_candle(row, candle)
                if result:
                    outcome, exit_price = result
                    connection.execute(
                        "UPDATE signals SET status=?, outcome=?, exit_price=?, closed_at=? WHERE id=? AND status='OPEN'",
                        (outcome, outcome, exit_price, str(candle.get("time") or ""), row["id"])
                    )
                    break
                if (candle_time - entry_time).total_seconds() >= 24 * 60 * 60:
                    connection.execute(
                        "UPDATE signals SET status='EXPIRED', outcome='EXPIRED', closed_at=? WHERE id=? AND status='OPEN'",
                        (str(candle.get("time") or ""), row["id"])
                    )
                    break
        new_id = None
        if signal_data and signal_data.get("signal") in ("BUY", "SELL"):
            entry_time = signal_data.get("candle_time")
            levels = (signal_data.get("entry_price"), signal_data.get("stop_loss"),
                      signal_data.get("take_profit_1"), signal_data.get("take_profit_2"),
                      signal_data.get("take_profit_3"))
            if entry_time and all(value is not None for value in levels):
                cursor = connection.execute(
                    """INSERT OR IGNORE INTO signals
                       (pair, direction, entry_time, created_at, entry_price, stop_loss,
                        tp1, tp2, tp3, confidence, provider)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (pair, signal_data["signal"], str(entry_time),
                     datetime.now(timezone.utc).isoformat(),
                     float(levels[0]), float(levels[1]), float(levels[2]),
                     float(levels[3]), float(levels[4]), signal_data.get("confidence"), provider)
                )
                if cursor.rowcount:
                    new_id = cursor.lastrowid
        connection.commit()
        return new_id
    finally:
        connection.close()

def get_history(limit=100, db_path=None):
    """Return newest history rows; limit=None returns the complete archive."""
    connection = _connect(db_path)
    try:
        if limit is None:
            rows = connection.execute("SELECT * FROM signals ORDER BY id DESC").fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM signals ORDER BY id DESC LIMIT ?",
                (max(1, min(int(limit), 500)),)
            ).fetchall()
        return [dict(row) for row in rows]
    finally:
        connection.close()

def get_performance(db_path=None):
    connection = _connect(db_path)
    try:
        rows = connection.execute("SELECT pair, status FROM signals").fetchall()
        total = len(rows)
        wins = sum(1 for row in rows if row["status"].startswith("TP") and row["status"].endswith("_HIT"))
        losses = sum(1 for row in rows if row["status"] == "STOP_LOSS")
        opened = sum(1 for row in rows if row["status"] == "OPEN")
        expired = sum(1 for row in rows if row["status"] == "EXPIRED")
        resolved = wins + losses
        by_pair = {}
        for row in rows:
            item = by_pair.setdefault(row["pair"], {"signals": 0, "wins": 0, "losses": 0, "open": 0})
            item["signals"] += 1
            if row["status"].startswith("TP") and row["status"].endswith("_HIT"):
                item["wins"] += 1
            elif row["status"] == "STOP_LOSS":
                item["losses"] += 1
            elif row["status"] == "OPEN":
                item["open"] += 1
            elif row["status"] == "EXPIRED":
                item["expired"] = item.get("expired", 0) + 1
        return {
            "total_signals": total, "resolved": resolved, "wins": wins, "losses": losses,
            "open": opened, "expired": expired,
            "win_rate": round((wins / resolved) * 100, 1) if resolved else None,
            "by_pair": by_pair,
            "note": "DEMO tracking only. Target hits count as wins; same-candle stop/target ambiguity counts as a stop loss."
        }
    finally:
        connection.close()
