from indicators import ema, rsi, atr, macd


def analyze_market(candles):
    if not candles or len(candles) < 60:
        return {
            "signal": "HOLD",
            "trend": "UNKNOWN",
            "reason": "Not enough market data"
        }

    close = [c["close"] for c in candles]
    high = [c["high"] for c in candles]
    low = [c["low"] for c in candles]

    ema9 = ema(close, 9)[-1]
    ema21 = ema(close, 21)[-1]
    ema50 = ema(close, 50)[-1]

    current_rsi = rsi(close, 14)
    current_atr = atr(high, low, close, 14)
    current_macd = macd(close)

    price = close[-1]

    if current_atr is None or current_rsi is None or current_macd is None:
        return {
            "signal": "HOLD",
            "trend": "UNKNOWN",
            "reason": "Indicators unavailable"
        }

    # Market trend classification
    if ema9 > ema21 > ema50 and price > ema50:
        trend = "STRONG BULLISH"
    elif ema9 > ema21:
        trend = "BULLISH"
    elif ema9 < ema21 < ema50 and price < ema50:
        trend = "STRONG BEARISH"
    elif ema9 < ema21:
        trend = "BEARISH"
    else:
        trend = "SIDEWAYS"

    # Existing signal scoring
    score = 0

    if ema9 > ema21 > ema50:
        score += 2
    elif ema9 < ema21 < ema50:
        score -= 2

    if price > ema50:
        score += 1
    elif price < ema50:
        score -= 1

    if current_macd > 0:
        score += 1
    elif current_macd < 0:
        score -= 1

    if current_rsi > 50:
        score += 1
    elif current_rsi < 50:
        score -= 1

    if score >= 3 and current_rsi < 70:
        signal = "BUY"
    elif score <= -3 and current_rsi > 30:
        signal = "SELL"
    else:
        signal = "HOLD"

    confidence = min(95, int(abs(score) / 5 * 100))

    if confidence >= 80:
        signal_strength = "STRONG"
    elif confidence >= 50:
        signal_strength = "MODERATE"
    else:
        signal_strength = "WEAK"

    stop_loss = None
    take_profit = None

    if signal == "BUY":
        stop_loss = price - (1.5 * current_atr)
        take_profit = price + (3 * current_atr)

    elif signal == "SELL":
        stop_loss = price + (1.5 * current_atr)
        take_profit = price - (3 * current_atr)

    ema_distance = abs(float(ema9) - float(ema50)) / price * 100

    if ema_distance >= 0.020:
        market_strength = "STRONG"
    elif ema_distance >= 0.010:
        market_strength = "MODERATE"
    else:
        market_strength = "WEAK"

    return {
        "signal": signal,
        "market_strength": market_strength,
        "trend": trend,
        "confidence": confidence,
        "signal_strength": signal_strength,
        "price": price,
        "rsi": round(float(current_rsi), 2),
        "ema9": round(float(ema9), 5),
        "ema21": round(float(ema21), 5),
        "ema50": round(float(ema50), 5),
        "atr": round(float(current_atr), 6),
        "macd": round(float(current_macd), 6),
        "stop_loss": round(float(stop_loss), 5) if stop_loss is not None else None,
        "take_profit": round(float(take_profit), 5) if take_profit is not None else None,
    }
