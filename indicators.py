import numpy as np


def ema(values, period):
    values = np.asarray(values, dtype=float)

    if len(values) < period:
        return None

    result = np.full(len(values), np.nan)
    alpha = 2 / (period + 1)

    result[period - 1] = np.mean(values[:period])

    for i in range(period, len(values)):
        result[i] = (
            alpha * values[i]
            + (1 - alpha) * result[i - 1]
        )

    return result


def rsi(values, period=14):
    values = np.asarray(values, dtype=float)

    if len(values) <= period:
        return None

    changes = np.diff(values)
    gains = np.maximum(changes, 0)
    losses = np.maximum(-changes, 0)

    avg_gain = np.mean(gains[:period])
    avg_loss = np.mean(losses[:period])

    for i in range(period, len(gains)):
        avg_gain = (
            avg_gain * (period - 1) + gains[i]
        ) / period

        avg_loss = (
            avg_loss * (period - 1) + losses[i]
        ) / period

    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def atr(high, low, close, period=14):
    high = np.asarray(high, dtype=float)
    low = np.asarray(low, dtype=float)
    close = np.asarray(close, dtype=float)

    if len(close) <= period:
        return None

    previous_close = close[:-1]

    true_range = np.maximum.reduce([
        high[1:] - low[1:],
        np.abs(high[1:] - previous_close),
        np.abs(low[1:] - previous_close),
    ])

    return float(np.mean(true_range[-period:]))


def macd(values):
    values = np.asarray(values, dtype=float)

    fast = ema(values, 12)
    slow = ema(values, 26)

    if fast is None or slow is None:
        return None

    macd_line = fast - slow
    valid = macd_line[~np.isnan(macd_line)]

    signal = ema(valid, 9)

    if signal is None:
        return None

    return float(valid[-1] - signal[-1])
