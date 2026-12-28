"""Deterministic, offline checks for the V2 scalping engine."""
from unittest.mock import patch
import scanner
from signals import analyze_market, confirm_scalping_signal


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
        assert confirm_scalping_signal({"signal": "BUY"}, "BEARISH")["signal"] == "HOLD"
        assert confirm_scalping_signal({"signal": "SELL"}, "BULLISH")["signal"] == "HOLD"
        missing = confirm_scalping_signal({"signal": "BUY"}, None)
        assert missing["signal"] == "HOLD" and "signal_note" in missing

    def risk_and_reward():
        buy = _analyse_with_values(105, {9: 104, 21: 103, 50: 102}, 60, 1)
        sell = _analyse_with_values(95, {9: 96, 21: 97, 50: 98}, 40, -1)
        assert buy["stop_loss"] < buy["price"] < buy["take_profit"], buy
        assert sell["take_profit"] < sell["price"] < sell["stop_loss"], sell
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
