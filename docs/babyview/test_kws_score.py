"""Checks for the keyword scorer in 14_kws_score.py on synthetic frame scores.

Run: python test_kws_score.py   (needs numpy and pandas; no data)
"""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location("kws", Path(__file__).parent / "14_kws_score.py")
kws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kws)

VOCAB = {"ɡ": 0, "o": 1, "ʊ": 2, "d": 3, "b": 4, "<blank>": 5}
KW = pd.DataFrame(dict(ipa=["ɡ o ʊ", "ɡ o ʊ d", "ɡ o ʊ b"], L=[3, 4, 4]))


def frames(path, p=0.99):
    """Log-probabilities whose greedy decode is `path` (list of symbols, one per frame)."""
    x = np.full((len(path), len(VOCAB)), np.log((1 - p) / (len(VOCAB) - 1)), np.float32)
    for t, s in enumerate(path):
        x[t, VOCAB[s]] = np.log(p)
    return x


def run(path, gap=10):
    kws.compile_keywords(KW, VOCAB)
    kws.G["gap"] = gap
    return kws.score(frames(path))


B = "<blank>"
# "goed" then a pause: the regularised form scores 0, the stem and the decoy do not
stem, goed, decoy = run([B, "ɡ", "o", B, "ʊ", "d"] + [B] * 12)
assert goed == 0 and stem < -3 and decoy < -3, (stem, goed, decoy)
# "go" then a pause: only the stem scores 0
stem, goed, decoy = run([B, "ɡ", "o", "ʊ"] + [B] * 12)
assert stem == 0 and goed < -3 and decoy < -3, (stem, goed, decoy)
# "go d..." running on into more speech ("go down"): no pause, so nothing scores 0
stem, goed, decoy = run(["ɡ", "o", "ʊ", "d", "o", "ʊ", "b", "o"] + [B] * 12)
assert goed < -3 and stem < -3, (stem, goed)
# segment end counts as a pause
stem, goed, decoy = run([B, "ɡ", "o", "ʊ", "d"])
assert goed == 0, goed
# phonemes spread over more than 0.24 s each are not counted: the best remaining alignment
# needs two substitutions, which is below the -2 per phoneme cut-off used for hits
stem, goed, decoy = run(["ɡ"] + [B] * 30 + ["o"] + [B] * 30 + ["ʊ", "d"] + [B] * 12)
assert goed < -2 * 4, goed
print("ok")
