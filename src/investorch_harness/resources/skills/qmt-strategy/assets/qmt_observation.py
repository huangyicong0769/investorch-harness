# Observation only: Big QMT built-in Python, no order functions.
import math

VERSION = "observation-1"
SYMBOL = "600000.SH"
CUTOFF = "20251231"


def five_bar_momentum(closes):
    if len(closes) != 6:
        raise ValueError("need exactly six completed daily closes")
    values = [float(value) for value in closes]
    if not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("closes must be finite and positive")
    return values[-1] / values[0] - 1.0


def init(ContextInfo):
    ContextInfo.observation_done = False


def handlebar(ContextInfo):
    if ContextInfo.observation_done:
        return
    data = ContextInfo.get_market_data_ex(
        fields=["close"],
        stock_code=[SYMBOL],
        period="1d",
        start_time="",
        end_time=CUTOFF,
        count=6,
        dividend_type="none",
        fill_data=False,
        subscribe=False,
    )
    frame = data.get(SYMBOL)
    if frame is None or len(frame) != 6 or "close" not in frame:
        print(VERSION, SYMBOL, CUTOFF, "SKIP: insufficient local history")
        return
    try:
        momentum = five_bar_momentum(frame["close"].tolist())
    except (TypeError, ValueError, OverflowError) as error:
        print(VERSION, SYMBOL, CUTOFF, "SKIP:", str(error))
        return
    print(
        VERSION,
        SYMBOL,
        CUTOFF,
        "last_bar",
        str(frame.index[-1]),
        "last_close",
        float(frame["close"].iloc[-1]),
        "five_bar_momentum",
        momentum,
        "OBSERVE_ONLY",
    )
    ContextInfo.observation_done = True
