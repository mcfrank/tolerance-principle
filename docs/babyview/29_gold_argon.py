"""Have Gemini (on Vertex AI) transcribe, or verify words in, the paper's hand-coded snippets.

Run on ccn2 after 28_gold_items.py. Sends snippet audio, and in the verify modes the ASR
words, to Vertex AI in the lab's Gemini project (see ~/.secrets/vlm-headcam.env). Vertex
terms: inputs are not used for training. Do NOT point this at the AI Studio endpoint. Mike
approved Vertex for further annotation on 2026-12-01. The model is told nothing about the
child's age, the pipeline's speaker labels or the coders' text.

Modes
  transcribe   one call per 30 s snippet: every utterance with start, end, speaker and kind
  verify30     one call per snippet: the whole snippet plus a numbered list of target words
               with their times. Per word: who spoke, whether the word was said, and a 0-100
               confidence that the target child said it
  verify3      one call per word: 3 s either side of the word, same three answers
Prompts
  plain        says who the target child is and nothing else
  informed     adds that the target child's voice is closest to the microphone, what young
               children's words and non-words sound like, and the two common mistakes of
               automatic transcripts (words over babble; adult speech given to the child)

Output (private, stays on ccn2): <work>/gold/argon_<mode>_<prompt>.csv. Resumable: rows
already written without an error are skipped. Prints counts only.

Usage:
  source ~/.secrets/vlm-headcam.env
  python 29_gold_argon.py --work /data2/mcfrank/tp_babyview --mode verify30 --prompt informed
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

PLAIN = (
    "These are audio clips from home recordings made by a camera worn on the head of a young child (the "
    "TARGET CHILD). Other people may be present: adults, other children, and TV or other media. Home audio "
    "is noisy. Judge only from what you can hear."
)
INFORMED = PLAIN + (
    "\n\nKeep in mind:\n"
    "- The camera is on the target child's head, so the target child's voice is the closest to the "
    "microphone. It is usually the loudest and clearest child voice, often with breathing or movement "
    "noise. A child who sounds further away is another child.\n"
    "- Young children's words are short and imprecisely pronounced (\"dat\" for \"that\", \"wawa\" for "
    "\"water\"). Count these as words when the intended word is recognisable.\n"
    "- Much of what young children produce is not words: babble, squeals, cries and grunts. Do not turn "
    "these into words.\n"
    "- Automatic transcripts of these recordings make two common mistakes. They write words over babble "
    "or noise. And they give an adult's or another child's speech to the target child. Adults often speak "
    "to children in a high-pitched, sing-song voice; that is still an adult."
)
SPEAKERS = "TARGET_CHILD, OTHER_CHILD, ADULT_F, ADULT_M, MEDIA (TV, phone, toy, music), NONE (nobody is speaking) or UNCLEAR"
QT = (
    "Transcribe everything said in this clip as a list of utterances, in order. For each give:\n"
    "- start_s and end_s: seconds from the start of the clip.\n"
    f"- speaker: {SPEAKERS.replace(', NONE (nobody is speaking)', '')}.\n"
    "- kind: WORDS = recognisable words; BABBLE = speech-like syllables with no recognisable word; VOCAL = "
    "cry, laugh, squeal or grunt.\n"
    "- text: the words, for WORDS; an empty string otherwise.\n"
    "Keep each utterance to at most 20 words and split longer ones. Return an empty list if nobody speaks."
)
QV = (
    "An automatic transcript placed the words below at the times shown (seconds from the start of the "
    "clip). It may be wrong about the word, and it does not say who spoke. For each numbered word, listen "
    "around that time and give:\n"
    "- n: the number of the word.\n"
    f"- speaker: who is speaking at that time. {SPEAKERS}.\n"
    "- said: YES if that word, or a recognisable child form of it, was said at about that time by anyone; "
    "NO if not; UNCLEAR.\n"
    "- target_child_said: a whole number from 0 to 100, your probability that the TARGET CHILD said this "
    "word at about this time.\n\n"
)
Speaker = Literal["TARGET_CHILD", "OTHER_CHILD", "ADULT_F", "ADULT_M", "MEDIA", "NONE", "UNCLEAR"]


class Utt(BaseModel):
    start_s: float
    end_s: float
    speaker: Speaker
    kind: Literal["WORDS", "BABBLE", "VOCAL"]
    text: str


class Clip(BaseModel):
    utterances: list[Utt]


class Ans(BaseModel):
    n: int
    speaker: Speaker
    said: Literal["YES", "NO", "UNCLEAR"]
    target_child_said: int


class Answers(BaseModel):
    answers: list[Ans]


def ask(client, model, system, audio, prompt, schema):
    cfg = types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json",
                                      response_schema=schema, temperature=0.0, max_output_tokens=16000)
    contents = [types.Part.from_bytes(data=audio, mime_type="audio/wav"), prompt]
    for attempt in range(6):
        try:
            r = client.models.generate_content(model=model, contents=contents, config=cfg)
            return r.parsed if r.parsed is not None else schema(**json.loads(r.text))
        except Exception as e:
            msg = str(e)
            transient = any(c in msg for c in ("429", "503", "500", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE"))
            if attempt == 5 or not transient:
                raise
            time.sleep(min(60, 2 ** attempt) + random.random())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--mode", choices=["transcribe", "verify30", "verify3"], required=True)
    ap.add_argument("--prompt", choices=["plain", "informed"], required=True)
    ap.add_argument("--model", default="gemini-4-argon")
    ap.add_argument("--location", default="global")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    G = a.work / "gold"
    system = PLAIN if a.prompt == "plain" else INFORMED
    snips = pd.read_csv(G / "argon_snippets.csv")
    items = pd.read_csv(G / "argon_items.csv", keep_default_na=False)
    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"], location=a.location,
                          http_options=types.HttpOptions(timeout=180_000))

    def one(job):
        key, wav, prompt, schema, ids = job
        out = dict(key=key, error="", answer="")
        try:
            r = ask(client, a.model, system, (G / "audio" / wav).read_bytes(), prompt, schema)
            if schema is Clip:
                out["answer"] = json.dumps([u.model_dump() for u in r.utterances])
            else:
                got = {x.n: x for x in r.answers}
                out["answer"] = json.dumps({ids[n]: got[n + 1].model_dump() for n in range(len(ids)) if n + 1 in got})
        except Exception as e:
            out["error"] = type(e).__name__ + ": " + str(e)[:120].replace("\n", " ")
        return out

    if a.mode == "transcribe":
        jobs = [(s, f"{s}.wav", QT, Clip, None) for s in snips.snip]
    elif a.mode == "verify30":
        jobs = []
        for s, x in items.groupby("snip"):
            lines = "\n".join(f'{i + 1}. "{r.word}" at {r.t0:.1f} to {r.t1:.1f} s' for i, r in enumerate(x.itertuples()))
            jobs.append((s, f"{s}.wav", QV + lines, Answers, list(x.item)))
    else:
        jobs = [(r.item, f"{r.item}.wav", QV + f'1. "{r.word}" at {r.c0:.1f} to {r.c1:.1f} s', Answers, [r.item])
                for r in items.itertuples()]
    out = G / f"argon_{a.mode}_{a.prompt}.csv"
    done = pd.read_csv(out, keep_default_na=False) if out.exists() else pd.DataFrame(columns=["key", "error", "answer"])
    done = done[done.error == ""]
    todo = [j for j in jobs if j[0] not in set(done.key)]
    if a.limit:
        todo = todo[:a.limit]
    res = []
    with ThreadPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(one, todo), 1):
            res.append(r)
            if i % 25 == 0 or i == len(todo):
                pd.concat([done, pd.DataFrame(res)], ignore_index=True).to_csv(out, index=False)
                print(f"{i}/{len(todo)}", flush=True)
    allr = pd.concat([done, pd.DataFrame(res)], ignore_index=True)
    allr.to_csv(out, index=False)
    bad = allr[allr.error != ""]
    print(f"{a.mode} {a.prompt}: {len(allr)} of {len(jobs)} calls in output, {len(bad)} with errors")
    if len(bad):
        print(bad.error.str.slice(0, 90).value_counts().head(5).to_string())
    if a.mode != "transcribe":
        n = sum(len(json.loads(x)) for x in allr.answer[allr.error == ""])
        print(f"answers returned for {n} words")


if __name__ == "__main__":
    main()
