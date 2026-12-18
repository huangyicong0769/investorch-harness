# A six-close historical observer

The [complete Python source](../assets/qmt_observation.py) observes `600000.SH` at the fixed cutoff `20251231`. The task is to report five-bar momentum from six completed daily closes. A rolling signal needs a different cutoff for each bar.

## Check the source

The observer requests six daily closes from local history with `dividend_type="none"`, `fill_data=False` and `subscribe=False`. It uses `last / first - 1`. A missing series, an incorrect length or a nonpositive or nonfinite close produces `SKIP`. A successful observation sets an in-process flag so repeated callbacks suppress duplicate output. A restart resets the flag. The code contains no order function.

Check the returned timestamp manually. Six rows alone cannot establish that the last trading day matches the intended cutoff. Run this one-snapshot example only after the cutoff and never treat it as evidence of what a historical callback could have known before that date.

## Local checks

Use the [file and test instructions](operations.md) and the [fixture checker](../scripts/check_observation.py). Eight pure cases cover rising, falling, flat, short, long, zero, NaN and infinite inputs. The first three expect +10%, −10% and zero. A simulated client also exercises the callback arguments, missing data, invalid data, a successful observation, a duplicate callback and a restart. A syntax or fixture failure requires checking the source before delivery.

## Operator checklist

1. Verify the installed Big QMT build and embedded Python support the [documented callbacks and data options](big-qmt.md).
2. Review the source before copying it into the built-in editor. Select the daily chart for `600000.SH` and verify the six local bars and end date. Check the client timezone and the meaning of the cutoff in this build.
3. Start the reviewed observer manually after the cutoff. Compare its version, symbol, last timestamp, last close and momentum with the expected values. Stop on incompatible callback, DataFrame or history behavior.
4. Stop the observer manually. Report the actual file path, local checks and remaining client checks. No live connectivity, fill or deployment is established by the fixture.
