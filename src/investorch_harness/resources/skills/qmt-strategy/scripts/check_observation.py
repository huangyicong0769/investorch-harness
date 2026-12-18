"""Check the fixed example with a local stand-in for market data."""

import ast
import io
import json
import math
import runpy
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace


class CloseColumn(list):
    def tolist(self):
        return list(self)

    @property
    def iloc(self):
        return self


class DailyFrame:
    def __init__(self, closes):
        self.close = CloseColumn(closes)
        self.index = ["20251224", "20251225", "20251226", "20251229", "20251230", "20251231"]

    def __len__(self):
        return len(self.close)

    def __contains__(self, name):
        return name == "close"

    def __getitem__(self, name):
        if name != "close":
            raise KeyError(name)
        return self.close


def check() -> dict:
    path = Path(__file__).resolve().parents[1] / "assets" / "qmt_observation.py"
    source = path.read_text(encoding="utf-8")
    ast.parse(source, filename=str(path), feature_version=(3, 8))
    compile(source, str(path), "exec")
    observer = runpy.run_path(str(path))
    momentum = observer["five_bar_momentum"]
    rising = [100, 101, 102, 103, 104, 110]
    for values, expected in ((rising, 0.1), ([100, 99, 98, 97, 96, 90], -0.1), ([100] * 6, 0.0)):
        if not math.isclose(momentum(values), expected):
            raise AssertionError("Incorrect six-close calculation")
    for invalid in ([100] * 5, [100] * 7, [0] * 6, [float("nan")] * 6, [float("inf")] * 6):
        try:
            momentum(invalid)
        except ValueError:
            continue
        raise AssertionError("Invalid observation accepted")

    requests = []
    local_data = {}

    def get_market_data_ex(**request):
        requests.append(request)
        return local_data

    client = SimpleNamespace(get_market_data_ex=get_market_data_ex)
    observer["init"](client)

    def observe():
        with redirect_stdout(io.StringIO()) as output:
            observer["handlebar"](client)
        return output.getvalue()

    if "SKIP" not in observe():
        raise AssertionError("Missing local history must be skipped")
    local_data["600000.SH"] = DailyFrame([float("nan")] * 6)
    if "SKIP" not in observe():
        raise AssertionError("Invalid local history must be skipped")
    local_data["600000.SH"] = DailyFrame(rising)
    output = observe()
    if "OBSERVE_ONLY" not in output or "last_bar 20251231" not in output or observe():
        raise AssertionError("Expected a single dated observation")
    observer["init"](client)
    if observe() != output:
        raise AssertionError("Restart should reset the observation flag")
    expected_request = {
        "fields": ["close"],
        "stock_code": ["600000.SH"],
        "period": "1d",
        "start_time": "",
        "end_time": "20251231",
        "count": 6,
        "dividend_type": "none",
        "fill_data": False,
        "subscribe": False,
    }
    if requests != [expected_request] * 4:
        raise AssertionError("Callback count or history request differs from the fixed example")
    return {"syntax": "pass", "pure_math_cases": 8, "simulated_callbacks": 5, "qmt_runtime": "not_executed"}


if __name__ == "__main__":
    print(json.dumps(check()))
