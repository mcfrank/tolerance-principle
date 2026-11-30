"""Have Gemini (on Vertex AI) do the listening task of CODING.md on the listening clips.

Run on ccn2. Sends each clip's audio, and in the second call the ASR word, to Vertex AI in
the lab's Gemini project (service account and project come from the environment; see
~/.secrets/vlm-headcam.env). Vertex terms: inputs are not used for training. Do NOT point
this at the AI Studio endpoint. The model is told nothing about the child's age, the
stratum, or the CDI.

Two calls per clip, as for human coders:
  1. audio + target window            -> speaker, speech_type, what_said
  2. audio + target window + ASR word -> word_match, irregular_form

With --protocol clip there is one call instead: transcribe the whole clip with a speaker
label per utterance, never showing the ASR word. The script then records, per clip, whether
the ASR word appears in an utterance by the target child, an adult, or anyone.

Output (private, stays on ccn2): <listening>/gemini_<model>.csv (or _clip.csv), one row per clip.
Resumable: clips already in the output with no error are skipped. Prints counts only.

Usage:
  source ~/.secrets/vlm-headcam.env
  python 19_gemini_rater.py --listening /data2/mcfrank/tp_babyview/listening --model gemini-4-argon
"""

import argparse
import json
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import pandas as pd
from google import genai
from google.genai import types
from pydantic import BaseModel

SYSTEM = (
    "You are coding short audio clips from home recordings made by a camera worn by a young child "
    "(the TARGET CHILD). The target child is usually the closest, loudest child voice. Each clip has a "
    "target word with about 1.5 s of context on either side. Judge only what happens inside the target "
    "window you are given; use the context only to work out who the speakers are. Home audio is noisy; "
    "use UNCLEAR when you cannot tell. Do not guess a word that is not audible."
)

Q1 = (
    "The target window is from {s:.2f} s to {e:.2f} s in this clip.\n"
    "Return JSON with:\n"
    '- "speaker": who is talking during the target window. CHI = the target child; ADULT_F / ADULT_M = an '
    "adult woman / man; OTHER_CHILD = a different child; OVERLAP_CHI_ADULT = the target child and an adult "
    "at the same time; MEDIA = TV, phone, toy or music; NONE = no speech (noise, crying, laughing, "
    "breathing); UNCLEAR.\n"
    '- "speech_type": only if the speaker includes the target child, else NA. WORD = a recognisable word or '
    "words; BABBLE = speech-like syllables with no recognisable word; VOCAL = cry, laugh, squeal or grunt; "
    "UNCLEAR.\n"
    '- "what_said": your best transcription of the target window only, or "" if there are no words.'
)

Q2 = (
    "The target window is from {s:.2f} s to {e:.2f} s in this clip. An automatic transcript says the word "
    'said in the target window is: "{w}".\n'
    "Return JSON with:\n"
    '- "word_match": MATCH = that word was said in the window; PARTIAL = close, for example a child form such '
    'as "dat" for "that"; NO_MATCH; UNCLEAR. Judge whoever spoke, child or adult.\n'
    '- "irregular_form": only if you hear, or the transcript word is, a form of an irregular verb (go, fall, '
    "eat, run, break, ...), else NA. Code what you HEAR: IRREG_PAST (went, fell); REGULARISED (goed, falled, "
    "eated); STEM (go, fall); OTHER (going, goes, gone); UNCLEAR."
)


class A1(BaseModel):
    speaker: Literal["CHI", "ADULT_F", "ADULT_M", "OTHER_CHILD", "OVERLAP_CHI_ADULT", "MEDIA", "NONE", "UNCLEAR"]
    speech_type: Literal["WORD", "BABBLE", "VOCAL", "UNCLEAR", "NA"]
    what_said: str


QC = (
    "Transcribe everything said in this clip, in order, as a list of utterances. For each give the speaker: "
    "TARGET_CHILD (the child wearing the camera), OTHER_CHILD, ADULT_F, ADULT_M, MEDIA (TV, phone, toy, music) "
    "or UNCLEAR. Write child speech as it sounds if it is not a clear word (for example \"ba ba\"), and leave "
    "out cries, laughs and noise. Keep each utterance to at most 20 words; write repeated babble once, not "
    "over and over. Return an empty list if nobody speaks."
)


class Utt(BaseModel):
    speaker: Literal["TARGET_CHILD", "OTHER_CHILD", "ADULT_F", "ADULT_M", "MEDIA", "UNCLEAR"]
    text: str


class Clip(BaseModel):
    utterances: list[Utt]


def toks(text):
    return "".join(c if c.isalpha() or c == "'" else " " for c in str(text).lower()).split()


def rate_clip(client, model, row):
    out = dict(batch=row.batch, clip_id=row.clip_id, error="")
    try:
        c = ask(client, model, Path(row.path).read_bytes(), QC, Clip)
        w = str(row.asr_word).lower()
        by = {u.speaker for u in c.utterances if w in toks(u.text)}
        out.update(n_utts=len(c.utterances), word_in_child="TARGET_CHILD" in by,
                   word_in_adult=bool(by & {"ADULT_F", "ADULT_M"}), word_anywhere=bool(by),
                   child_speaks=any(u.speaker == "TARGET_CHILD" for u in c.utterances),
                   utts=json.dumps([u.model_dump() for u in c.utterances]))
    except Exception as e:
        out["error"] = type(e).__name__ + ": " + str(e)[:120].replace("\n", " ")
    return out


class A2(BaseModel):
    word_match: Literal["MATCH", "PARTIAL", "NO_MATCH", "UNCLEAR"]
    irregular_form: Literal["IRREG_PAST", "REGULARISED", "STEM", "OTHER", "UNCLEAR", "NA"]


def ask(client, model, audio, prompt, schema):
    cfg = types.GenerateContentConfig(system_instruction=SYSTEM, response_mime_type="application/json",
                                      response_schema=schema, temperature=0.0, max_output_tokens=8000)
    contents = [types.Part.from_bytes(data=audio, mime_type="audio/wav"), prompt]
    for attempt in range(6):
        try:
            r = client.models.generate_content(model=model, contents=contents, config=cfg)
            return r.parsed if r.parsed is not None else schema(**json.loads(r.text))
        except Exception as e:
            msg = str(e)
            transient = any(c in msg for c in ("429", "503", "500", "RESOURCE_EXHAUSTED", "UNAVAILABLE",
                                               "DEADLINE"))
            if attempt == 5 or not transient:
                raise
            time.sleep(min(60, 2 ** attempt) + random.random())


def rate(client, model, row):
    out = dict(batch=row.batch, clip_id=row.clip_id, error="")
    try:
        audio = Path(row.path).read_bytes()
        a1 = ask(client, model, audio, Q1.format(s=row.target_start_s, e=row.target_end_s), A1)
        a2 = ask(client, model, audio, Q2.format(s=row.target_start_s, e=row.target_end_s, w=row.asr_word), A2)
        out.update(a1.model_dump())
        out.update(a2.model_dump())
    except Exception as e:
        out["error"] = type(e).__name__ + ": " + str(e)[:120].replace("\n", " ")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--listening", type=Path, required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--protocol", choices=["window", "clip"], default="window")
    ap.add_argument("--location", default=os.environ.get("GOOGLE_CLOUD_LOCATION"),
                    help="Vertex location; 'global' is needed for some newer models and gives no "
                         "guarantee about where requests are processed (approved by Mike 2026-11-29)")
    a = ap.parse_args()
    sheets = []
    for batch, d in [(1, a.listening), (2, a.listening / "batch2")]:
        s = pd.read_csv(d / "sheet.csv", usecols=["clip_id", "file", "target_start_s", "target_end_s", "asr_word"],
                        keep_default_na=False)
        sheets.append(s.assign(batch=batch, path=[str(d / f) for f in s.file]))
    s = pd.concat(sheets, ignore_index=True)
    out = a.listening / (f"gemini_{a.model}.csv" if a.protocol == "window" else f"gemini_{a.model}_clip.csv")
    fn = rate if a.protocol == "window" else rate_clip
    done = pd.read_csv(out, keep_default_na=False) if out.exists() else pd.DataFrame(columns=["clip_id", "error"])
    done = done[done.error == ""]
    todo = s[~s.clip_id.isin(done.clip_id)]
    if a.limit:
        todo = todo.sample(a.limit, random_state=0)
    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location=a.location,
                          http_options=types.HttpOptions(timeout=180_000))    # ms per request
    res = []
    with ThreadPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(lambda r: fn(client, a.model, r), todo.itertuples()), 1):
            res.append(r)
            if i % 25 == 0 or i == len(todo):          # checkpoint, so a killed run keeps its work
                pd.concat([done, pd.DataFrame(res)], ignore_index=True).to_csv(out, index=False)
                print(f"{i}/{len(todo)}", flush=True)
    allr = pd.concat([done, pd.DataFrame(res)], ignore_index=True)
    allr.to_csv(out, index=False)
    bad = allr[allr.error != ""]
    print(f"{a.model}: {len(allr)} clips in output, {len(bad)} with errors")
    if len(bad):
        print(bad.error.str.slice(0, 90).value_counts().head(5).to_string())


if __name__ == "__main__":
    main()
