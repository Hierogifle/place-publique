import numpy as np
import pandas as pd
import pytest

from flowview import compare
from flowview import evaluate as ev


def frame():
    # 4 day images with >= 5 people (one in high crowd), 2 nearly empty, 2 at night
    rows = [(True, 10, 12, "haute"), (True, 20, 18, "basse"), (True, 10, 10, "basse"), (True, 40, 44, "basse"),
            (True, 2, 3, "basse"), (True, 0, 2, "basse"), (False, 0, 1, "basse"), (False, 3, 2, "basse")]
    df = pd.DataFrame(rows, columns=["jour", "vrai", "compté", "affluence"])
    df["écart"] = df["compté"] - df["vrai"]
    df["erreur rel."] = (df["écart"].abs() / df["vrai"]).where(df["vrai"] >= 5)
    df["biais rel."] = (df["écart"] / df["vrai"]).where(df["vrai"] >= 5)
    return df


def test_thresholds_follow_evaluation_md():
    ci = compare.thresholds_with_ci(frame())
    s1, s2, s3, s4, s5 = (ci[n][0] for n in compare.S_NAMES)
    assert s1 == pytest.approx(np.median([0.2, 0.1, 0.0, 0.1]))
    assert s2 == pytest.approx(1.5)                     # |3 - 2| and |2 - 0|
    assert s3 == pytest.approx(np.mean([0.2, -0.1, 0.0, 0.1]))
    assert s4 == pytest.approx(0.2)                     # the high-crowd image only
    assert s5 == pytest.approx(0.5)                     # excess only: one extra at night, one missing ignored
    assert all(lo <= v <= hi for v, lo, hi in ci.values())


def test_every_compared_configuration_is_defined():
    assert set(compare.INFO) <= set(ev.CONFIGS)
    assert all(ev.CONFIGS[n][0].startswith("models/") for n in compare.INFO)
