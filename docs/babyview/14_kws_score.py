"""Aim 2 (pilot 2): keyword search for regularised past forms in BabAR's frame scores.

Run on ccn2 after 11_babar_full.py (CPU only). Independent of the ASR transcript: every
segment the VTC 2.0 rerun labels KCHI or OCH is searched, plus FEM/MAL segments in one
recording in ten (control).

Score. For a keyword with phonemes q, and frame costs c_t(k) = log p_t(k) - max_k log p_t(k)
(0 for the phoneme BabAR's greedy decode picks), the score is the best CTC alignment of q to
any stretch of the segment, summed in costs, plus the cost of --gap blank frames after it.
So 0 means the greedy decode contains q followed by a pause (or the segment end), and the
score falls as the decode disagrees. The pause requirement removes look-alikes that run on
("go down", "eat it"). Stretches longer than 0.24 s per phoneme are not counted.

Keywords (pronunciations from CMUdict, mapped to BabAR's symbols as in 07_word_scores.py):
  stem          irregular verbs with attested overregularisations (overreg_forms.csv)
  overreg       stem + regular past ending ("goed"); flagged if it sounds like a real word
  overreg_past  irregular past + regular ending ("wented")
  past          the correct irregular forms ("went")
  decoy         stem + a different final consonant at the same voicing (b/g for d, p/k for t),
                dropped if it sounds like a real word
  reg_stem, reg_past, reg_decoy   the same for regular verbs on the CDI checklist: a positive
                control, since correct regular pasts must rise with age

Outputs in <work>/p2 (private): kws_keywords.csv, kws_hits.csv (video, label, segment row,
keyword, score; only scores of at least -2 per phoneme), kws_audio.csv (frames searched).

Usage: python 14_kws_score.py --work /data2/mcfrank/tp_babyview --procs 48
"""

import argparse
import json
from multiprocessing import Pool
from pathlib import Path

import cmudict
import numpy as np
import pandas as pd

CONS = {"B": "b", "CH": "t ʃ", "D": "d", "DH": "ð", "F": "f", "G": "ɡ", "HH": "h", "JH": "d ʒ",
        "K": "k", "L": "l", "M": "m", "N": "n", "NG": "ŋ", "P": "p", "R": "ɹ", "S": "s", "SH": "ʃ",
        "T": "t", "TH": "θ", "V": "v", "W": "w", "Y": "j", "Z": "z", "ZH": "ʒ"}
VOW = {"AA": "ɑ", "AE": "æ", "AH": "ʌ", "AO": "ɔ", "AW": "a ʊ", "AY": "a ɪ", "EH": "ɛ", "ER": "ɜ",
       "EY": "e ɪ", "IH": "ɪ", "IY": "i", "OW": "o ʊ", "OY": "ɔ ɪ", "UH": "ʊ", "UW": "u"}
VOICELESS = {"p", "k", "f", "s", "ʃ", "θ"}
NEG = np.float32(-1e9)
G = {}          # globals for workers


def arpa_to_ipa(pron):
    out = []
    for p in pron:
        b = p.rstrip("012")
        if b == "AH" and p.endswith("0"):
            out.append("ə")
        elif b in VOW:
            out.extend(VOW[b].split())
        else:
            out.extend(CONS[b].split())
    return out


def suffix_kind(stem):
    return "ɪd" if stem[-1] in ("t", "d") else "t" if stem[-1] in VOICELESS else "d"


ENDING = {"ɪd": ["ɪ", "d"], "t": ["t"], "d": ["d"]}
DECOY = {"ɪd": [["ɪ", "b"], ["ɪ", "ɡ"]], "t": [["p"], ["k"]], "d": [["b"], ["ɡ"]]}


def build_keywords(ref):
    cmu = cmudict.dict()
    real = {}
    for w, prons in cmu.items():
        for p in prons:
            real.setdefault(" ".join(arpa_to_ipa(p)), set()).add(w)

    def pron(w):
        p = cmu.get(str(w).lower())
        return arpa_to_ipa(p[0]) if p else None

    lex = pd.read_csv(ref / "verb_lexicon.csv")
    forms = pd.read_csv(ref / "verb_form_lemma.csv")
    over = pd.read_csv(ref / "overreg_forms.csv")
    irregular = set(lex.lemma[lex.irregular == 1])
    rows = []

    def add(lemma, kind, form, ipa, group):
        rows.append(dict(lemma=lemma, type=kind, form=form, ipa=" ".join(ipa), L=len(ipa), group=group,
                         real_word=bool(real.get(" ".join(ipa), set()) - {form})))

    def stem_family(lem, sp, group, pre):
        k = suffix_kind(sp)
        add(lem, pre + "stem", lem, sp, group)
        add(lem, pre + ("overreg" if group == "irregular" else "past"),
            lem + ("d" if lem.endswith("e") else "ed"), sp + ENDING[k], group)
        for d in DECOY[k]:
            add(lem, pre + "decoy", lem + "+" + "".join(d), sp + d, group)

    for lem in sorted(set(over.lemma) & irregular - {"be", "have", "do"}):
        sp = pron(lem)
        if sp is None:
            continue
        stem_family(lem, sp, "irregular", "")
        fl = set(forms.form[forms.lemma == lem])
        for f in sorted(fl - set(over.form) - {lem, lem + "s", lem + "es"}):
            p = pron(f)
            if p is not None and not f.endswith("ing") and p != sp:
                add(lem, "past", f, p, "irregular")
        for f in sorted(over.form[over.lemma == lem]):
            for base in (f[:-2], f[:-1], f[:-3]):
                if base != lem and base in fl and pron(base) is not None and pron(base) != sp:
                    add(lem, "overreg_past", f, pron(base) + ENDING[suffix_kind(pron(base))], "irregular")
                    break
    for lem in sorted(lex.lemma[(lex.irregular == 0) & (lex.cdi_checklist == 1)]):
        sp = pron(lem)
        if sp is not None:
            stem_family(lem, sp, "regular", "reg_")
    kw = pd.DataFrame(rows).drop_duplicates(["lemma", "type", "ipa"]).reset_index(drop=True)
    kw = kw[~(kw.type.str.endswith("decoy") & kw.real_word) & (kw.L <= 8)].reset_index(drop=True)
    kw.insert(0, "kw", np.arange(len(kw)))
    return kw


def compile_keywords(kw, vocab):
    blank = vocab["<blank>"]
    pad = len(vocab)                      # extra column of NEG costs
    K, S = len(kw), 2 * kw.L.max() - 1
    sym = np.full((K, S), pad, np.int64)
    allow2 = np.zeros((K, S), bool)
    for i, ipa in enumerate(kw.ipa):
        ids = [vocab[p] for p in ipa.split()]
        ext = [blank] * (2 * len(ids) - 1)
        ext[0::2] = ids
        sym[i, :len(ext)] = ext
        for s in range(2, len(ext)):
            allow2[i, s] = ext[s] != blank and ext[s] != ext[s - 2]
    G.update(sym=sym, allow2=allow2, last=2 * kw.L.values - 2, ar=np.arange(K), blank=blank,
             dmax=12 * kw.L.values, L=kw.L.values.astype(np.float32))


def score(x):
    """Best keyword score in one segment; x is frames x classes log-probabilities."""
    sym, allow2, last, ar = G["sym"], G["allow2"], G["last"], G["ar"]
    T, K = x.shape[0], sym.shape[0]
    c = x - x.max(1, keepdims=True)
    B = np.concatenate([[0.0], np.cumsum(c[:, G["blank"]], dtype=np.float64)])
    t1 = np.arange(T) + 1
    pc = (B[np.minimum(t1 + G["gap"], T)] - B[t1]).astype(np.float32)
    ce = np.concatenate([c, np.full((T, 1), NEG, np.float32)], 1)
    alpha = np.full(sym.shape, NEG, np.float32)
    start = np.zeros(sym.shape, np.int32)
    best = np.full(K, NEG, np.float32)
    s1, s2 = np.empty_like(alpha), np.full_like(alpha, NEG)
    st1, st2 = np.empty_like(start), np.zeros_like(start)
    for t in range(T):
        s1[:, 0], s1[:, 1:] = 0.0, alpha[:, :-1]
        st1[:, 0], st1[:, 1:] = t, start[:, :-1]
        s2[:, 2:] = alpha[:, :-2]
        s2[~allow2] = NEG
        st2[:, 2:] = start[:, :-2]
        take1 = s1 > alpha
        m = np.where(take1, s1, alpha)
        st = np.where(take1, st1, start)
        take2 = s2 > m
        m = np.where(take2, s2, m)
        st = np.where(take2, st2, st)
        alpha = ce[t][sym] + m
        start = st
        val = np.where((t - start[ar, last] + 1) <= G["dmax"], alpha[ar, last] + pc[t], NEG)
        np.maximum(best, val, out=best)
    return best


def do_video(job):
    vid, adult = job
    P2 = G["P2"]
    s = pd.read_csv(P2 / "seg" / f"{vid}.csv", usecols=["label", "frame0", "n_frames"])
    labs = ["KCHI", "OCH"] + (["FEM", "MAL"] if adult else [])
    s = s[(s.frame0 >= 0) & s.label.isin(labs)]
    audio = [(vid, lab, int(g.n_frames.sum()), len(g)) for lab, g in s.groupby("label")]
    out = []
    if len(s):
        lp = np.load(P2 / "post" / f"{vid}.npz")["lp"]
        for r in s.itertuples():
            x = lp[r.frame0:r.frame0 + r.n_frames].astype(np.float32)
            if (x.argmax(1) != G["blank"]).sum() < 2:
                continue
            b = score(x)
            for k in np.flatnonzero(b >= -2.0 * G["L"]):
                out.append((vid, r.label, r.Index, k, round(float(b[k]), 3)))
    return audio, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--babar", type=Path, default=Path("/data2/mcfrank/BabAR"))
    ap.add_argument("--procs", type=int, default=48)
    ap.add_argument("--gap", type=int, default=10, help="blank frames required after the keyword (50/s)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", default="kws")
    a = ap.parse_args()
    P2 = a.work / "p2"
    vocab = json.load(open(a.babar / "weights" / "vocab-phoneme-tinyvox.json"))
    kw = build_keywords(a.work)
    kw.to_csv(P2 / f"{a.tag}_keywords.csv", index=False)
    print(kw.groupby(["group", "type"]).agg(n=("kw", "size"), lemmas=("lemma", "nunique"),
                                            real_word=("real_word", "sum"), mean_L=("L", "mean")).round(2))
    compile_keywords(kw, vocab)
    G.update(P2=P2, gap=a.gap)
    lst = pd.read_csv(P2 / "list.tsv", sep="\t")
    jobs = [(v, i % 10 == 0) for i, v in enumerate(lst.video_id)]
    if a.limit:
        jobs = jobs[:a.limit]
    audio, hits = [], []
    with Pool(a.procs) as pool:
        for n, (au, out) in enumerate(pool.imap_unordered(do_video, jobs, chunksize=4)):
            audio += au
            hits += out
            if (n + 1) % 1000 == 0:
                print(f"{n + 1}/{len(jobs)} recordings, {len(hits)} candidate rows", flush=True)
    pd.DataFrame(audio, columns=["video_id", "label", "frames", "segs"]).to_csv(P2 / f"{a.tag}_audio.csv", index=False)
    pd.DataFrame(hits, columns=["video_id", "label", "seg", "kw", "score"]).to_csv(P2 / f"{a.tag}_hits.csv", index=False)
    au = pd.DataFrame(audio, columns=["video_id", "label", "frames", "segs"])
    print("hours searched:", (au.groupby("label").frames.sum() / 50 / 3600).round(1).to_dict(),
          " candidate rows:", len(hits))


if __name__ == "__main__":
    main()
