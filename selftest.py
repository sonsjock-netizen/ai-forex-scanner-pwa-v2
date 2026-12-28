"""Deterministic, offline checks for the V2 scalping engine."""
from unittest.mock import patch
import tempfile
import os
import scanner
from signals import analyze_market, confirm_scalping_signal
from signal_tracker import process_market, get_history, get_performance


def _analyse_with_values(price, ema_values, rsi_value, macd_value):
    candles = [
        {"time": str(i), "open": price, "high": price + 1,
         "low": price - 1, "close": price, "volume": 1}
        for i in range(60)
    ]

    def fake_ema(values, period):
        return [ema_values[period]] * len(values)

    with patch("signals.ema", side_effect=fake_ema), \
         patch("signals.rsi", return_value=rsi_value), \
         patch("signals.atr", return_value=2.0), \
         patch("signals.macd", return_value=macd_value):
        return analyze_market(candles)


def run_self_tests():
    tests = []

    def record(name, fn):
        try:
            fn()
            tests.append({"test": name, "status": "PASS"})
        except Exception as error:
            tests.append({"test": name, "status": "FAIL",
                          "detail": str(error) or type(error).__name__})

    def signal_directions():
        buy = _analyse_with_values(105, {9: 104, 21: 103, 50: 102}, 60, 1)
        sell = _analyse_with_values(95, {9: 96, 21: 97, 50: 98}, 40, -1)
        hold = _analyse_with_values(105, {9: 104, 21: 103, 50: 102}, 75, 1)
        assert buy["signal"] == "BUY", buy
        assert sell["signal"] == "SELL", sell
        assert hold["signal"] == "HOLD", hold

    def timeframe_confirmation():
        assert confirm_scalping_signal({"signal": "BUY"}, "STRONG BULLISH")["signal"] == "BUY"
        assert confirm_scalping_signal({"signal": "SELL"}, "BEARISH")["signal"] == "SELL"
        rejected = confirm_scalping_signal({
            "signal": "BUY", "entry_price": 100, "stop_loss": 98,
            "take_profit": 104, "take_profit_1": 102,
            "take_profit_2": 104, "take_profit_3": 106
        }, "BEARISH")
        assert rejected["signal"] == "HOLD"
        assert rejected["entry_price"] is None and rejected["stop_loss"] is None
        assert rejected["take_profit_1"] is None and rejected["take_profit_2"] is None
        assert rejected["take_profit_3"] is None
        missing = confirm_scalping_signal({"signal": "BUY"}, None)
        assert missing["signal"] == "HOLD" and "signal_note" in missing

    def risk_and_reward():
        buy = _analyse_with_values(105, {9: 104, 21: 103, 50: 102}, 60, 1)
        sell = _analyse_with_values(95, {9: 96, 21: 97, 50: 98}, 40, -1)
        assert buy["entry_price"] == buy["price"] and sell["entry_price"] == sell["price"]
        assert buy["stop_loss"] < buy["entry_price"] < buy["take_profit_1"] < buy["take_profit_2"] < buy["take_profit_3"], buy
        assert sell["take_profit_3"] < sell["take_profit_2"] < sell["take_profit_1"] < sell["entry_price"] < sell["stop_loss"], sell
        assert buy["take_profit"] == buy["take_profit_2"]
        assert sell["take_profit"] == sell["take_profit_2"]
        assert buy["risk_reward_ratio"] == 2.0 and buy["risk_levels_valid"] is True
        assert sell["risk_reward_ratio"] == 2.0 and sell["risk_levels_valid"] is True

    def confidence_and_quality():
        for result in (
            _analyse_with_values(105, {9: 104, 21: 103, 50: 102}, 60, 1),
            _analyse_with_values(95, {9: 96, 21: 97, 50: 98}, 40, -1),
            _analyse_with_values(105, {9: 104, 21: 103, 50: 102}, 75, 1),
        ):
            checks = result["quality_checks"]
            assert 0 <= result["confidence"] <= 95
            assert checks["indicators_available"] is True
            assert checks["confidence_valid"] is True
            assert checks["signal_strength_valid"] is True
            if result["signal"] in ("BUY", "SELL"):
                assert checks["risk_levels_valid"] is True

    def provider_fallback():
        fake_candles = [{"close": 1.0}]
        with patch.object(scanner, "get_twelve_data", return_value=None) as td, \
             patch.object(scanner, "get_alpha_vantage_data", return_value=None) as av, \
             patch.object(scanner, "get_finnhub_data", return_value=fake_candles) as fh, \
             patch.object(scanner, "get_yahoo_data") as yahoo:
            candles, source = scanner.get_market_data_with_source("EURUSD=X", "5m", "5d")
            assert candles == fake_candles and source == "Finnhub"
            td.assert_called_once()
            av.assert_called_once()
            fh.assert_called_once()
            yahoo.assert_not_called()


    def signal_tracking():
        db_path = tempfile.mktemp(suffix=".sqlite3")
        sample = {
            "signal": "BUY", "candle_time": "2026-01-01T00:00:00+00:00",
            "entry_price": 100.0, "stop_loss": 98.0,
            "take_profit_1": 101.0, "take_profit_2": 102.0,
            "take_profit_3": 103.0, "confidence": 80
        }
        try:
            process_market("EURUSD=X", [{"time": sample["candle_time"]}], sample, "Test", db_path)
            process_market("EURUSD=X", [{"time": sample["candle_time"]}], sample, "Test", db_path)
            process_market("EURUSD=X", [
                {"time": "2026-01-01T00:05:00+00:00", "high": 101.2, "low": 99.5}
            ], None, "Test", db_path)
            history = get_history(db_path=db_path)
            assert len(history) == 1, history
            assert history[0]["status"] == "TP1_HIT", history
            stats = get_performance(db_path)
            assert stats["wins"] == 1 and stats["resolved"] == 1, stats
        finally:
            if os.path.exists(db_path):
                os.remove(db_path)

    record("DEMO signal history and outcome tracking", signal_tracking)
    record("BUY / SELL / HOLD signal validation", signal_directions)
    record("5m entry vs 15m trend confirmation", timeframe_confirmation)
    record("Stop-loss / take-profit / 1:2 risk-reward", risk_and_reward)
    record("Confidence / strength / indicator quality", confidence_and_quality)
    record("Automatic provider fallback order", provider_fallback)

    passed = sum(1 for item in tests if item["status"] == "PASS")
    return {
        "status": "passed" if passed == len(tests) else "failed",
        "mode": "DEMO",
        "live_trading": "disabled",
        "strategy": "SCALPING_ONLY",
        "passed": passed,
        "total": len(tests),
        "tests": tests,
        "note": "Offline logic checks only; this is not a live-market accuracy or profitability test."
    }
