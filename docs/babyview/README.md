# BabyView export: how it was made

*Scripts and this note drafted with Claude Opus 5.5; not yet reviewed by a human.*

This answers `docs/HANDOFF.md`. The protected transcripts stayed on ccn2; only the
files below were produced from them. They live in `data/babyview/` (git-ignored).

## Pipeline

1. `01_cdi_items.R` (run locally on the webCDI exports, `data_june_2026`): wide
   exports → long item file. Keeps subject number, age, form and item responses
   only. Background/demographic columns and free-text sentence examples are dropped.
2. `02_build_tokens.py` (ccn2): reads the BabyView **2026.1**
   `merged_transcripts_parsed.csv` (spaCy tokens, punctuation dropped), takes the child
   from the `video_id` prefix and the recording date from its second field, and computes age
   from `demogs.csv` `date_birth_rounded`. Keeps children with **≥ 100,000 words (all
   speakers)** who also have a CDI, assigns random pseudonyms (`bv01`…; the key stays on
   ccn2), and writes the token table and pseudonymised CDI files.
3. `docs/babyview_export.py` (unchanged), run with
   `--speaker speaker --target-child-value KCHI --word spacy_token_text
   --lemma spacy_token_lemma --pos spacy_pos --recording video_id`.
4. Recording hours (`hours_lb`) were added to `child_totals.csv`, and children without
   transcript ages were removed from the CDI files.

## What came out

- 51 children have 2026.1 transcripts, 33 have a CDI, and 24 have both a CDI and at least
  100k words. One of the 24 (`bv13`) has no birth date in `demogs.csv`, so their
  transcripts can't be given ages. They were dropped, leaving **23 children**.
- 124 CDI administrations: 51 WG at 9–16 months and 73 WS at 17–32 months. 34 of them
  have at least 2,000 target-child verb tokens within ±2 months.
- 902k target-child tokens, of which 168k are whitelisted verb tokens. `hours_lb` totals
  about 2,128 h.
- Disclosure check: every lemma is in `verb_lexicon.csv`. Every surface form is in
  `verb_form_lemma.csv` or `overreg_forms.csv`, except one rule-generated form (`casted`).

## Caveats

- **Speaker labels are automatic diarisation.** `KCHI` (key child) vs `OCH` (other child)
  vs `FEM`/`MAL` is model output, so child counts include attribution errors. About 13% of
  all tokens are `unknown`; they count as "input" (not the target child) in
  `input_verb_counts.csv`.
- **ASR, not hand transcription.** Child speech, especially at young ages, is
  under-recognised and sometimes normalised toward adult forms. That could suppress
  overregularisations like *goed*.
- **Age** is accurate to about ±1 week, because DOB is rounded to the 1st or 15th.
  `age_month = floor(age_days / 30.44)`. CDI `age_month` is the webCDI age at
  administration.
- `hours_lb` sums each recording's last-word end time, so it is a lower bound on
  recorded time.
- `n_tokens_all` in `child_totals.csv` counts target-child tokens only, as the export
  script defines it. `child_summary.csv` gives all-speaker and `KCHI` word totals per
  child.
- CDI `value`: `produces` / `understands` (WG) / blank for checklist items;
  `not yet` / `sometimes` / `often` for the `word_endings` questions. Only
  completed English administrations are included.

## Contamination diagnostics (`03_diagnostics.py`, 2026-11-20)

For the same 23 children (6.8M tokens; 902k labelled KCHI):

| age (months) | KCHI share of tokens | KCHI verb rate | adult verb rate |
|---|---|---|---|
| <14 | 0.084 | 0.192 | 0.218 |
| 14–17 | 0.101 | 0.188 | 0.219 |
| 18–21 | 0.114 | 0.173 | 0.217 |
| 22–25 | 0.167 | 0.173 | 0.217 |
| 26+ | 0.211 | 0.192 | 0.213 |

The rate of verbs from the whitelist among KCHI tokens is flat with age and close to
the adult rate, even before 14 months. So the words in KCHI segments look like adult
language at every age. None of the transcript-side signals bring the rate under 14 months
anywhere near zero:

- **ASR score.** The top score quartile has the lowest rate, but it is still 0.13 under
  14 months.
- **Pure-KCHI utterances.** The rate is 0.16; 22% of utterances carry more than one
  speaker label.
- **`speaker_id` cluster agreement.** It makes no difference: the rate is 0.19 whatever
  the cluster's majority voice type.

KCHI utterances under 14 months are short (median 1 token), which fits real child
vocalisations that the ASR has turned into words as well as adult speech labelled as the
child. The text can't tell these apart.

**Until an audio-based fix exists, treat `child_verb_counts.csv` and `child_verb_forms.csv`
as unusable for measuring child production.**

Audio on ccn2: 6,030 of 12,374 recordings, holding 52.5% of tokens, have an mp3 in
`2025.2/mp3`. None of these recordings is in `2026.1/mp3` yet. The rest would have to be
staged from GCS/Oak.

## BabAR pilot (`04`–`06`, `run_pilot.sh`, 2026-11-20)

**Audio:** all 2026.1 audio is already on ccn2 at `/ccn2b/dataset/babyview/2026.1/mp3/`
(16,305 mp3s; one extraction failure is listed in `outputs/mp3_failures.tsv`). Nothing
needs staging.

**Pilot set:** up to 3 random recordings per child per band, each with ≥ 20 KCHI tokens.
That gives 66 recordings under 14 months (22 children) and 40 at 26 months or older
(14 children). The run used BabAR 1.4.2 with its bundled VTC 2.0, on one A40, in about
5 minutes.

**A. Existing labels vs a fresh VTC 2.0 run** (token midpoints). FEM tokens: 93% fall in
VTC 2.0 FEM segments. MAL tokens: 92% fall in MAL segments. KCHI tokens: 81% fall in KCHI
segments (69% under 14 months, 89% at 26+). This fits the existing labels being VTC 2.0
(differences in thresholds or chunking would explain the rest), and it confirms that the
mp3s line up with the transcript times.

**B. BabAR output** (share of segments where BabAR returns no phonemes):

| segments | <14 mo | 26+ mo |
|---|---|---|
| VTC 2.0 KCHI | 0.156 | 0.107 |
| existing-transcript KCHI stretches | 0.387 | 0.201 |
| VTC 2.0 FEM/MAL (control) | 0.812 | 0.785 |

The control works: BabAR mostly returns nothing for adult speech. If the
existing-transcript stretches are a mixture of child-like and adult-like segments, about
35% of them under 14 months, and about 14% at 26+, behave like adult speech.

**C. Do Whisper's words match what BabAR hears?** This is a normalised edit distance on
consonant skeletons, compared against a shuffled pairing within the same band:

| band | segments | matched | shuffled (sd) |
|---|---|---|---|
| <14 | single word (430) | 0.846 | 0.850 (0.006) |
| <14 | multi-word (204) | 0.813 | 0.843 (0.004) |
| 26+ | single word (224) | 0.846 | 0.875 (0.006) |
| 26+ | multi-word (172) | 0.690 | 0.785 (0.007) |

At 26+ months the words carry real acoustic signal. Under 14 months, single words are
indistinguishable from chance: the words Whisper assigns to infant vocalisations are
largely invented.

**D. KCHI verb rate under filters.** Under 14 months the rate is 0.191 unfiltered and 0.197
when restricted to tokens that VTC 2.0 calls KCHI *and* where BabAR heard something. The
adult rate is 0.218. Cleaning up the speaker labels doesn't fix the verb counts, because
what remains is mostly real child vocalisation with hallucinated words on top.

**Takeaway:** diarization explains part of the contamination (roughly a third of the
child-labelled stretches under 14 months), but ASR hallucination is the larger problem.
Filters on segments won't recover child verb counts. Words need to be checked acoustically
one at a time.

## Per-word acoustic support (`07_word_scores.py`, `08_word_score_summary.py`, 2026-11-20)

**Method.** For each transcript token, take BabAR's CTC frame log-probs over the token's
time window ±0.1 s, inside the usual 20 s context. Compute the log-likelihood of the ASR
word's pronunciation (CMUdict mapped to BabAR's symbols), then *support*: the share of 50
length-matched null words (same phoneme count, same speaker and band) that it beats. If a
word is invented, support is uniform: 10% of tokens reach ≥ 0.9 by chance. The first
version used nulls that weren't length-matched, and short words won by default. That bias
is fixed: support is now flat across word length.

| tokens | n | mean support | share ≥ 0.9 |
|---|---|---|---|
| FEM <14 | 2,515 | 0.73 | 0.46 |
| FEM 26+ | 1,423 | 0.77 | 0.55 |
| KCHI <14 | 3,374 | 0.60 | 0.28 |
| KCHI 26+ | 5,088 | 0.73 | 0.49 |

- BabAR's frames *do* encode adult phonetics even though its greedy output is blank.
  Support therefore detects invented words, not adult speech.
- Under 14 months, 28% of KCHI tokens reach ≥ 0.9. That's about what you'd get if roughly
  a third of the stretches were real adult speech and the rest invented words on infant
  vocalisations.

**KCHI verb rate under filters** (*child voice* = VTC 2.0 rerun says KCHI and BabAR heard the
stretch; *no adult* = the token's time span touches no VTC FEM/MAL segment; adult rate 0.22):

| filter | <14: n, verb rate | 26+: n, verb rate |
|---|---|---|
| none | 3,374, 0.195 | 5,088, 0.210 |
| support ≥ 0.9 | 944, 0.154 | 2,505, 0.193 |
| child voice + no adult + support ≥ 0.9 | 434, 0.177 | 1,845, 0.216 |

Even with every filter applied, the words under 14 months still look like adult speech.
The most likely explanation is adult speech (perhaps infant-directed) that *both*
BabyHuBERT-based classifiers attribute to the child, so their errors are correlated. Only
listening can settle it.

**Irregular verbs (pilot).** There are 627 KCHI tokens of lemmas with attested
overregularisations. Only 59 at 26+ months were heard by the ASR as the irregular form, and
in about 5% of those the regularised form wins by more than 2 nats, the same rate as under
14 months, i.e. noise. The best-candidate table is biased toward the "irregular" category,
which has several candidate forms per lemma. The pilot is far too small to detect
overregularisations at child base rates (a few percent of irregular past tokens).

**Status:** the scorer is calibrated as a detector of invented words, but it doesn't
produce a clean infant word stream. The next decisive step is human listening to a sample
of the filtered tokens.

## Listening check (`09_listening_sheet.py`, `CODING.md`, 2026-11-20)

There are 249 clips in `/data2/mcfrank/tp_babyview/listening/` on ccn2 (private; not in this
repo). Each is a target word with ±1.5 s of context, median 3.2 s. Strata (coders see
none of this):

| stratum | n | why |
|---|---|---|
| A: <14 mo, every filter passed | 60 | what are the puzzling adult-like "child" words? |
| B: <14 mo, child voice, support < 0.5 | 30 | should be invented words on babble |
| C: 26+ mo, every filter passed | 50 | precision of the filter where the words carry signal |
| D: 26+ mo, child voice, support < 0.5 | 30 | what the filter throws away |
| E: 26+ mo irregular verbs (30 most regularised-sounding + 29 random) | 59 | any real *goed*-type forms? |
| F: adult (FEM), support ≥ 0.9 | 20 | coder sanity check |

`sheet.csv` is shuffled, carries no stratum, age or scores, and has `double_code` set on 51
rows. `key.csv` holds the strata and scores. Coding instructions are in `CODING.md`.

### Listening batch 2: unticked verbs (`18_listening_unticked.py`, 2026-11-29)

*This subsection drafted with Claude Fable 5.2; not yet reviewed by a human.*

It was added after the pilot 2 results below, to test directly whether child-labelled tokens
of verbs the parent has not ticked are real productions. There are 100 clips in
`listening/batch2/` on ccn2 (private), with the same sheet columns as the first batch. They
were uploaded to the Stanford Drive folder `babyview-babar-check` on 2026-11-29 as two zips
and the `coding_sheet_batch2` sheet.

- **Frame:** tokens labelled KCHI, of CDI checklist verbs, in recordings from 2 months before
  to 3 months after a CDI given at 22+ months. That is 7,243 tokens of unticked verbs and
  23,600 of ticked verbs, from 14 children; 752 tokens longer than 3 s were left out.
- **Sample:** 60 unticked (14 children, 29 verbs, median age 25.8 months) and 40 ticked
  (10 children, 17 verbs, median age 28.5 months), with at most 2 tokens per child and verb
  and a cap per child. 27 clips are marked for double coding.
- **No acoustic filter** was applied, because the question is about the raw child-labelled
  counts. The VTC rerun has the key child at the token midpoint for 90% of the unticked
  sample and 93% of the ticked sample.
- **Precision:** with 60 clips, a share near one half has a 95% interval of about ±13 points.

`key.csv` holds stratum, verb, CDI status and window counts, and stays out of coders' view.

### Listening batch 3: which child? (`24_listening_speaker.py`, 2026-11-30)

*This subsection drafted with Claude Fable 5.2; not yet reviewed by a human.*

It was drawn after the batch 1 codes and the sibling refit (below) showed that another
child's speech is the main speaker error in about half the homes. It measures how often a
child-labelled verb token is another child at the ages that matter, and whether the VTC rerun
can flag those tokens. There are 120 clips in `listening/batch3/` on ccn2 (private). They were
uploaded to the Stanford Drive folder `babyview-babar-check` on 2026-11-30 as eight zips and the
`coding_sheet_batch3` sheet.

- **Frame:** tokens labelled KCHI, of CDI checklist verbs, at 22+ months, from the multi-child
  homes: 8,762 tokens from 8 of the 12 children (the other 4 have none at these ages); 239
  tokens longer than 3 s and tokens used in batches 1 and 2 were left out.
- **Flag:** other-child speech in the VTC rerun overlapping the token (±0.25 s). 21% of the
  frame is flagged (5% to 32% by child). The rerun also has the key child at the token for
  41% of flagged tokens and 96% of unflagged ones.
- **Sample:** 60 flagged and 60 unflagged, 7 children and 26 verbs in each, at most 12 clips
  per child and stratum, median age 27 months. 31 clips are marked for double coding.
- **Clips:** ±5 s of context (median 10.3 s), so a coder can compare voices.
- **Task:** speaker in the target window, with a new `CHILD_UNSURE` code, and whether another
  child is audible anywhere in the clip. Instructions are in `CODING.md`.
- **Estimate:** the other-child rate in the frame is 0.21 × (rate in flagged) + 0.79 × (rate
  in unflagged). With 60 clips per stratum, each rate has a 95% interval of about ±12 points
  at worst, and the unflagged rate, expected near 5%, about ±6.

### Gemini as a listener: pilot on the 349 clips (`19_gemini_rater.py`, `20_gemini_summary.py`, `run_gemini.sh`, 2026-11-29)

*This subsection drafted with Claude Fable 5.2; not yet reviewed by a human. It was written
before any human codes existed; the batch 1 comparison is in the next subsection.*

**Bottom line.** Gemini 4 Argon is a much better listener than Gemini 2.5 Flash, which accepts
almost any word it is shown. With Argon, child-labelled tokens of verbs the parent ticked are
confirmed more often than tokens of unticked verbs on every measure, and unticked verbs are
still confirmed for roughly a third to a half of tokens. That fits some unticked verbs being
really produced. It is not established: Argon also hears a child word in 31–50% of the
filtered tokens under 14 months, which cannot all be real.

**Setup.** Vertex AI, the lab's Gemini project, audio sent inline. `gemini-2.5-flash` ran in
`us-central1`. `gemini-4-argon` is only served from the global endpoint, which gives no
guarantee about where requests are processed; Mike approved that for this pilot. Neither
model was told the child's age, the stratum or the CDI.

**Protocol 1: the coder task.** Two calls: speaker and speech type for the target window,
then the ASR word is shown and the model judges a match. "Child word" = target child speaking,
a recognisable word, and the ASR word matches or partly matches. 348 of 349 clips per model.

| stratum | n | Flash: word matches | Flash: child word | Argon: word matches | Argon: child word |
|---|---|---|---|---|---|
| A: <14 mo, all filters passed | 60 | 0.78 | 0.48 [0.36, 0.61] | 0.73 | 0.50 [0.38, 0.62] |
| B: <14 mo, low acoustic support | 30 | 0.47 | 0.23 [0.12, 0.41] | 0.20 | 0.07 [0.02, 0.21] |
| C: 26+ mo, all filters passed | 50 | 0.92 | 0.68 [0.54, 0.79] | 0.96 | 0.94 [0.84, 0.98] |
| D: 26+ mo, low acoustic support | 29–30 | 0.70 | 0.53 [0.36, 0.70] | 0.48 | 0.34 [0.20, 0.53] |
| E: 26+ mo irregular verbs | 59 | 0.83 | 0.76 [0.64, 0.85] | 0.63 | 0.54 [0.42, 0.66] |
| F: adult control | 20 | 1.00 | 0.05 [0.01, 0.24] | 1.00 | 0.15 [0.05, 0.36] |
| G: 22+ mo, unticked verbs | 59–60 | 0.90 | 0.68 [0.55, 0.78] | 0.57 | 0.47 [0.35, 0.59] |
| H: 22+ mo, ticked verbs | 40 | 0.90 | 0.80 [0.65, 0.90] | 0.80 | 0.78 [0.62, 0.88] |

- **Flash anchors on the word it is shown.** It says "match" for 47% of the tokens BabAR's
  scores do not support under 14 months, and 90% for both verb strata. Argon says 20% and
  separates the verb strata (unticked minus ticked: −0.31 [−0.49, −0.13]).
- **Speakers.** Flash calls the adult control adult 95% of the time, Argon 85%.
- **Regularised forms.** Flash heard none. Argon heard one, among the 59 irregular-verb
  clips, and coded 16 of those as unclear.
- **The models disagree a lot on this protocol:** kappa 0.31 for speaker and 0.30 for child
  word.

**Protocol 2: whole-clip transcription with speaker labels**, ASR word never shown. The
script then checks who says the word (exact word form only). Coded: 341 clips for Flash,
347 for Argon. The prompt gained a length limit on babble after Flash's first pass truncated
24 outputs; 16 Flash clips were coded with the amended prompt.

| stratum | Flash: in a target-child utterance | Argon: in a target-child utterance | Argon: only in an adult utterance | Argon: nowhere |
|---|---|---|---|---|
| A: <14 mo, all filters passed | 0.34 [0.23, 0.47] | 0.31 [0.20, 0.43] | 0.02 | 0.44 |
| B: <14 mo, low acoustic support | 0.00 [0.00, 0.12] | 0.00 [0.00, 0.11] | 0.07 | 0.90 |
| C: 26+ mo, all filters passed | 0.58 [0.44, 0.71] | 0.56 [0.42, 0.69] | 0.04 | 0.40 |
| D: 26+ mo, low acoustic support | 0.10 [0.04, 0.26] | 0.23 [0.12, 0.41] | 0.10 | 0.67 |
| E: 26+ mo irregular verbs | 0.34 [0.24, 0.47] | 0.31 [0.20, 0.43] | 0.10 | 0.59 |
| F: adult control | 0.10 [0.03, 0.30] | 0.00 [0.00, 0.17] | 0.84 | 0.16 |
| G: 22+ mo, unticked verbs | 0.27 [0.17, 0.39] | 0.30 [0.20, 0.43] | 0.05 | 0.60 |
| H: 22+ mo, ticked verbs | 0.38 [0.24, 0.53] | 0.45 [0.31, 0.60] | 0.05 | 0.45 |

- **The controls behave for both models.** Adult speech is found and placed with an adult.
  Tokens BabAR's scores do not support are rarely found in a child utterance. So three
  acoustic models agree on which words are invented.
- **The models agree better here:** kappa 0.54 for "word in a target-child utterance" and 0.70
  for "word anywhere in the clip".
- **Unticked against ticked verbs (Argon):** 30% against 45% blind, and 47% against 78% when
  shown the word.
- **The under-14-month floor is unexplained.** Both models hear the word from the target
  child in about a third of the filtered tokens under 14 months (half when shown the word).
  Siblings, adult speech in a child-like register, and babble that sounds like a short word
  are all possible. A quick check argues against babble being the main source: child-labelled
  verb tokens under 12 months have nearly the adults' distribution (the same top verbs; 36%
  have two phonemes or fewer against 29% for adults).
- **Recall on child speech is unknown,** so the blind rates are lower bounds on confirmed
  tokens, not rates of real production.

**Next.** Compare both protocols and both models with the RA's codes when they return
(`20_gemini_summary.py` takes the coded sheets). Do not scale up before that.

### Human codes for batch 1 (`20_gemini_summary.py`, `21_human_checks.py`, 2026-11-30)

*This subsection drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** One coder has coded all 249 batch 1 clips. Three things follow. The puzzling
"child" words under 14 months are mostly another child, and mostly in one family. At 26+
months the acoustic filter gives 82% real target-child words, but it also throws away tokens
that are real half the time. Gemini 4 Argon is a fair judge of whether a child said the word
and a poor judge of which child.

**What was read.** Only the categorical columns of the coded sheet (`speaker`, `speech_type`,
`word_match`, `irregular_form`, `double_code`, `coder`) were pulled from Drive and copied to
ccn2. The free-text columns (`what_said`, `notes`) were not read. No second coder yet, so
there is no human reliability figure and no ceiling to hold the models against.

"Target-child word" = target child speaking, a recognisable word, and the ASR word matches
or partly matches. Intervals are Wilson 95%.

| stratum | n | target child | other child | adult | target child, not a word | ASR word matches | target-child word |
|---|---|---|---|---|---|---|---|
| A: <14 mo, all filters passed | 60 | 0.50 | 0.47 | 0.02 | 0.30 | 0.70 | 0.15 [0.08, 0.26] |
| B: <14 mo, low acoustic support | 30 | 0.87 | 0.07 | 0.07 | 0.73 | 0.27 | 0.13 [0.05, 0.30] |
| C: 26+ mo, all filters passed | 50 | 0.96 | 0.02 | 0.02 | 0.06 | 0.86 | 0.82 [0.69, 0.90] |
| D: 26+ mo, low acoustic support | 30 | 0.80 | 0.10 | 0.07 | 0.13 | 0.63 | 0.50 [0.33, 0.67] |
| E: 26+ mo irregular verbs | 59 | 0.81 | 0.08 | 0.08 | 0.17 | 0.63 | 0.49 [0.37, 0.62] |
| F: adult control | 20 | 0.00 | 0.05 | 0.95 | 0.00 | 1.00 | 0.00 [0.00, 0.16] |

- **Under 14 months, filtered tokens (A).** 47% are another child, and in 42% of clips
  another child says the ASR word. This is concentrated: 28 other-child clips come from 6 of
  the 18 children, and 20 of them from one child. The VTC rerun called all of these the key
  child, so neither VTC version separates a sibling from the wearer. The coder heard a
  target-child word in 9 clips, from 4 children.
- **Under 14 months, unsupported tokens (B).** 73% are the target child making a sound that
  is not a word, as expected for invented words.
- **The filter at 26+ months.** By acoustic support over strata C, D and E: 73% target-child
  words at support of 0.9 or more (83 clips), 45% below 0.5 (44 clips). The filter raises
  precision and costs a lot of recall.
- **Irregular verbs (E).** The coder marked no regularised form. The `irregular_form` column
  is blank for 46 of the 59 clips, though the ASR word is an irregular verb form in all of
  them, so this is weaker than it looks. The one clip Argon called regularised the coder
  marked as an irregular past, not matching the ASR word.
- **Coder's own labels.** Two clips have `OVERLAP_OTHER_CHILD`, which is not in the
  instructions; they are counted as other child here. Two have speaker `CHI` with speech type
  `NONE`.

**Models against the coder** (truth = the coder's target-child word; 241–249 clips):

| model, protocol | sensitivity | specificity | precision | kappa |
|---|---|---|---|---|
| Flash, coder task | 0.73 [0.64, 0.81] | 0.60 [0.52, 0.68] | 0.55 [0.46, 0.63] | 0.32 |
| Flash, whole clip | 0.53 [0.43, 0.62] | 0.85 [0.78, 0.90] | 0.70 [0.59, 0.79] | 0.39 |
| Argon, coder task | 0.82 [0.74, 0.89] | 0.71 [0.63, 0.78] | 0.65 [0.56, 0.72] | 0.51 |
| Argon, whole clip | 0.56 [0.46, 0.66] | 0.89 [0.83, 0.93] | 0.77 [0.66, 0.86] | 0.48 |

- **Argon cannot tell the children apart.** Of the 40 clips the coder gave to another child,
  Argon gave 35 to the target child. Half of its 44 false alarms on the coder task are clips
  where the coder heard another child say the word.
- **Scored as "some child said the word",** Argon on the coder task has sensitivity 0.83,
  specificity 0.82, precision 0.83 and kappa 0.64 (Flash: 0.71, 0.67, 0.70, 0.38).
- **Among the 11 children with no other-child clip** (106 clips), Argon's precision for a
  target-child word is 0.76, with sensitivity 0.81 and specificity 0.79.
- **Adults.** Argon gave 9 of the coder's 30 adult clips to the child.
- **Stratum shares.** Outside stratum A, Argon's share of target-child words is within 0.16
  of the coder's in every stratum (C 0.94 against 0.82, D 0.34 against 0.50, E 0.54 against
  0.49, B 0.07 against 0.13, F 0.15 against 0.00). In A it is 0.50 against 0.15; the coder's
  share for any child is 0.57.
- **The blind whole-clip protocol** misses nearly half of the coder's target-child words
  (it requires the exact word form in the transcription) and is more specific.

**What this changes.**

- The infant null used for Aim 1 (child-labelled verb tokens under 12 months) contains
  sibling speech, concentrated in a few families. It is not only adult leakage and invented
  words.
- Any use of Argon to confirm child-labelled tokens needs a way to handle other children:
  restrict to families where none is heard, or model it.
- A second coder on the 51 double-coded rows would give the human agreement that Argon's
  kappa of 0.51 has to be read against.

## Pilot 2: full BabAR run (2026-11-29)

*This section drafted with Claude Fable 5.2; not yet reviewed by a human.*

Plan and pre-stated checks: [PILOT2.md](PILOT2.md). `10_full_select.py` lists all 12,374
recordings (23 children, with mp3 and age, about 2,200 hours); `11_babar_full.py` and
`run_full.sh` run VTC 2.0 and BabAR over them and save BabAR's frame scores.

**Run:** five A40s on ccn2-14, 3 h 8 min, no failures. All 12,374 recordings have segment
tables; 2 have no scoreable segments. Outputs in `/data2/mcfrank/tp_babyview/p2`: 22 GB of
frame scores, 5.9 GB of VTC frame probabilities.

### Aim 1: are false child-labelled tokens stable with age? (`12_leakage.py`, `13_leakage_checks.py`)

**Bottom line.** No, not in total. Child-labelled verb tokens per adult verb token rise about
1.7 times between under 12 months and 14–18 months in the same children, at ages when
parents report almost no verbs. The acoustically detectable part of the leakage is stable,
but it is only about a seventh of the false tokens. A correction that scales with the
adults' token count is therefore not enough. Child-labelled counts do carry signal about
which verbs a child produces, but only for verbs the adults say often.

**Quantities** (per child and age window): K = tokens labelled KCHI; Kf = K after the acoustic
filter (VTC rerun has KCHI and no adult at the token midpoint, and BabAR returned phonemes);
A = tokens labelled FEM or MAL. Intervals are child-level bootstrap 95%.

**Estimator 1 and the overall rate: verb K/A by age.** Under 12 months every token is false.

| age (months) | children | K/A | Kf/A |
|---|---|---|---|
| <10 | 13 | 0.073 [0.046, 0.113] | 0.030 [0.017, 0.051] |
| 10–12 | 16 | 0.090 [0.062, 0.126] | 0.039 [0.023, 0.061] |
| 12–14 | 22 | 0.110 [0.076, 0.146] | 0.048 [0.030, 0.071] |
| 14–18 | 22 | 0.128 [0.099, 0.153] | 0.060 [0.044, 0.075] |
| 18–22 | 22 | 0.134 [0.105, 0.170] | 0.067 [0.050, 0.086] |
| 22–26 | 15 | 0.206 [0.156, 0.262] | 0.128 [0.096, 0.162] |
| 26–30 | 14 | 0.286 [0.214, 0.361] | 0.217 [0.149, 0.279] |
| 30+ | 12 | 0.294 [0.228, 0.425] | 0.234 [0.173, 0.353] |

**Within-child change from under 12 months** (children with at least 1,000 adult verb tokens
in both windows; ratio of rates, later over earlier):

| measure | 12–14 months (14 children) | 14–18 months (15 children) |
|---|---|---|
| verbs, K/A | 1.48 [1.02, 2.07] | 1.69 [1.25, 2.23] |
| verbs, Kf/A | 1.54 [0.96, 2.40] | 1.88 [1.31, 2.86] |
| KCHI tokens the rerun calls adult, per adult token | 1.12 [0.90, 1.45] | 1.10 [0.87, 1.45] |

Children keep their rank: the under-12-month rate correlates 0.81 (Spearman) with the
14–18-month rate, so the rate is a stable property of the child or household even though
its level drifts.

**Estimator 2: CDI verbs by parent report** (108 of 124 administrations have at least 10,000
adult tokens in the window from 2 months before to 3 months after the CDI age):

| CDI age | share of verbs reported | K/A, not reported | K/A, reported | not reported, relative to the child's own under-12-month rate |
|---|---|---|---|---|
| <14 | 0.002 | 0.090 [0.064, 0.119] | – | 1.21 [0.94, 1.43] |
| 14–18 | 0.02 | 0.132 [0.094, 0.155] | 0.111 [0.084, 0.150] | 1.48 [0.86, 2.08] |
| 18–22 | 0.10 | 0.119 [0.090, 0.151] | 0.185 [0.150, 0.223] | 1.15 [0.82, 2.19] |
| 22–26 | 0.41 | 0.181 [0.127, 0.259] | 0.295 [0.242, 0.342] | 3.3 [2.5, 5.0] |
| 26+ | 0.68 | 0.161 [0.112, 0.280] | 0.321 [0.254, 0.422] | 4.0 [2.4, 9.2] |

The last column uses 15 children with an under-12-month rate (5–6 of them at 22+). The rise
at 22+ months could be false tokens growing with the child's own speech, or real verbs the
parent did not tick. The two can't be separated here.

**Estimator 3: acoustic leakage.** KCHI tokens where the rerun puts an adult and no KCHI at
the midpoint are 0.010–0.016 per adult token at every age (flat). A mixture estimate from how
often BabAR returns nothing gives 0.019–0.027 up to 22 months and falls to about zero by 30
months. Either way, acoustically detectable leakage is a small part of the 0.07–0.13 total
under 18 months. The rest is invented words on child vocalisations, or adult speech both
classifiers attribute to the child.

**Go / no-go.** At 18+ months, verbs the parent reports get about twice the child-labelled
tokens per adult token as verbs the parent does not, in every frequency bin (for example
0.30 against 0.14 for verbs with 10–49 adult tokens). So the pre-stated check passes in
aggregate. For single verbs the signal depends on frequency. Probability that the reported
verb has the higher child-labelled count, for pairs in the same administration and the same
log2 bin of adult count:

| adult tokens of the verb in the window | pairs | probability (0.5 = chance) |
|---|---|---|
| 1–9 | 2,849 | 0.50 [0.46, 0.55] |
| 10–49 | 2,247 | 0.56 [0.51, 0.62] |
| 50–199 | 697 | 0.66 [0.58, 0.73] |
| 200+ | 86 | 0.88 [0.73, 0.95] |

- The acoustic filter does not improve this (0.87 at 200+, 0.67 at 50–199).
- Without matching, the child-labelled count predicts parent report (0.62) no better than
  the adults' count alone (0.63).
- The median CDI verb has only 10–14 adult tokens in a five-month window, so most verbs are
  in the bins where the count carries little.

**What this means for the correction.** Subtracting a fixed rate times the adults' count
under-corrects after 12 months. False tokens appear to grow with how much the child
vocalises, so the next thing to try is a rate per second of child vocalisation, and
restricting verb matching to verbs with enough adult tokens.

### Aim 1 follow-up: a child-speech exposure, and the next-CDI check (`16_aim1_tables.py`, `17_aim1_rates.py`)

**Bottom line.** False verb tokens track how much the child vocalises, not how much the
adults say. A model with both terms, fitted under 12 months, cuts the drift by 14–18 months
from 1.55 to 1.30 times expected (1.19 with a per-child scale) but does not remove it.
Whether the remaining excess on verbs the parent has not ticked is real production cannot
be settled from these data: counts of unticked verbs predict the next CDI only weakly.

**Exposures.** Within-child change in child-labelled verb tokens from under 12 months
(ratio of rates, 14–15 children):

| exposure | 12–14 months | 14–18 months |
|---|---|---|
| per adult verb token | 1.48 [1.02, 2.07] | 1.69 [1.25, 2.23] |
| per hour of child speech (VTC rerun) | 1.22 [1.00, 1.43] | 1.34 [1.06, 1.53] |
| per hour of the transcript's child-labelled stretches | 1.03 [0.84, 1.25] | 1.21 [0.92, 1.43] |

The last row is partly circular (the tokens sit inside those stretches), so the rerun's
child speech is the exposure used below.

**Two-term model**, fitted to recordings under 12 months:
K = 0.0085 × (adult verb tokens) + 298 × (hours of child speech).

- The child-speech term carries 90% of the expected false tokens under 12 months.
- The adult-token coefficient (0.0085) is close to the acoustic leakage estimate above
  (0.010–0.016 per adult token), so the two agree on how much real leakage there is.

Observed / expected for all whitelist verbs:

| age (months) | adult tokens only | both terms | both, per-child scale (15 children) |
|---|---|---|---|
| <10 | 0.88 [0.55, 1.38] | 0.93 [0.75, 1.18] | (fitted) |
| 10–12 | 1.09 [0.76, 1.53] | 1.04 [0.84, 1.33] | (fitted) |
| 12–14 | 1.32 [0.92, 1.80] | 1.24 [1.02, 1.44] | 1.13 [0.98, 1.25] |
| 14–18 | 1.55 [1.17, 1.85] | 1.30 [1.08, 1.49] | 1.19 [1.05, 1.33] |
| 18–22 | 1.62 [1.26, 2.06] | 1.28 [1.11, 1.50] | 1.31 [1.13, 1.54] |
| 22–26 | 2.48 [1.85, 3.16] | 1.64 [1.31, 1.97] | 1.79 [1.42, 2.10] |
| 26–30 | 3.45 [2.62, 4.38] | 2.11 [1.74, 2.38] | 2.65 [1.75, 3.37] |
| 30+ | 3.54 [2.74, 5.04] | 2.36 [2.05, 2.78] | 2.79 [1.95, 4.11] |

**CDI verbs, observed / expected under the two-term model** (refitted on CDI verbs):

| CDI age | not ticked | ticked |
|---|---|---|
| <14 | 1.16 [0.95, 1.48] | – |
| 14–18 | 1.53 [1.13, 1.84] | 1.54 [1.30, 1.83] |
| 18–22 | 1.33 [1.09, 1.56] | 1.93 [1.70, 2.21] |
| 22–26 | 1.54 [1.25, 2.00] | 2.54 [2.23, 2.75] |
| 26+ | 1.55 [1.27, 2.04] | 2.76 [2.43, 3.06] |

Unticked verbs no longer climb after 14 months (they reached 3–4 times expected under the
adult-only rate). This does not show the excess is false: child speech includes real speech,
so this exposure would absorb real but unreported verbs as well.

**Calls on single verbs.** A verb counts as above the false level if K ≥ 3 and
K > E + 2√(φE), with overdispersion φ = 10.7 estimated from unticked verbs under 18 months.
For verbs with 50+ adult tokens in the window:

| CDI age | ticked verbs above | unticked verbs above |
|---|---|---|
| 18–22 | 0.26 [0.13, 0.43] | 0.08 [0.03, 0.14] |
| 22–26 | 0.48 [0.34, 0.58] | 0.15 [0.04, 0.32] |
| 26+ | 0.47 [0.36, 0.57] | 0.13 [0.03, 0.33] |

For verbs with 10–49 adult tokens the shares are 0.15 or less in every cell. At 18+ months
a median of 20 of the 103 CDI verbs have 50+ adult tokens in the window, covering 24% of
ticked verbs.

**Next-CDI check.** Among verbs unticked at one CDI, are the ones ticked at the child's next
CDI (median 3 months later; 903 of 5,991) those with more child-labelled tokens, compared
with still-unticked verbs the adults say equally often (same log2 bin)?

| recordings used | all verbs | 10–49 adult tokens | 50+ adult tokens |
|---|---|---|---|
| 2 months before the first CDI up to the next | 0.55 [0.51, 0.58] | 0.59 [0.54, 0.63] | 0.60 [0.54, 0.67] |
| 2 months before the first CDI only | 0.51 [0.49, 0.53] | 0.58 [0.52, 0.64] | 0.55 [0.43, 0.65] |

- There is a small signal, mostly from 22 months: verbs about to be ticked get 0.21
  [0.16, 0.29] child-labelled tokens per adult token against 0.13 [0.10, 0.21] for those
  that stay unticked.
- Most of it comes from recordings after the first CDI, which fits the child starting to say
  the verb between the two CDIs. Restricted to recordings before the first CDI, which is the
  test of under-reporting at that CDI, the result is close to chance overall.
- So these data neither confirm nor rule out real productions behind unticked verbs. A
  listening stratum of child-labelled tokens of unticked verbs at 22+ months is the direct
  test; the current listening sheet has no such stratum.

### Aim 1 refit: homes with and without another child (`22_aim1_siblings.py`, `23_sibling_flag.py`, 2026-11-30)

*This subsection drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** Another child in the home roughly doubles the false child-labelled verb
rate under 12 months. With the null refitted on single-child homes, the rate there is flat
to 12 months, about 20% higher at 12–18 months, and climbs from 22 months. Verbs the parent
has not ticked still come in at twice the infant rate at 22+ months in single-child homes,
so siblings do not explain that excess.

**Splitting the homes.** The VTC rerun's other-child share of all child speech, per child,
is bimodal: 11 children at 0.04 or less, 12 at 0.13 or more (median 0.37). The split matches
the listening codes. In the 12 multi-child homes the coder gave 43% of child-labelled clips
under 14 months to another child (29 of 67) and 16% at 26+ months (8 of 51). In the single-child
homes it was 1 of 23 and 1 of 88. There is no sibling field in the demographics file, so the
split rests on the classifier.

**Under 12 months** (child-labelled verb tokens, bootstrap over children):

| homes | children | per hour of child-labelled speech | per 1,000 adult verb tokens |
|---|---|---|---|
| single-child | 8 | 247 [205, 291] | 61 [32, 96] |
| multi-child | 9 | 462 [376, 543] | 119 [82, 179] |

**Refitted model** (K = λ · adult verb tokens + μ · hours of child-labelled speech, fitted
under 12 months): single-child homes λ = 0.0058, μ = 223 per hour; multi-child homes
λ = 0.0142, μ = 406; all homes, as before, λ = 0.0085, μ = 298. A third term for hours of
other-child speech, fitted on all homes, gives λ = 0.0020, μ = 252, and 210 per other-child
hour.

Observed / expected, each group against its own fit:

| age (months) | single-child homes | children | multi-child homes | children |
|---|---|---|---|---|
| <10 | 0.99 [0.86, 1.07] | 7 | 0.91 [0.65, 1.23] | 6 |
| 10–12 | 1.00 [0.72, 1.19] | 7 | 1.04 [0.89, 1.21] | 9 |
| 12–14 | 1.19 [1.00, 1.28] | 10 | 1.11 [0.99, 1.16] | 12 |
| 14–18 | 1.23 [1.16, 1.32] | 10 | 1.11 [0.96, 1.24] | 12 |
| 18–22 | 1.39 [1.19, 1.58] | 10 | 1.08 [0.91, 1.29] | 12 |
| 22–26 | 1.85 [1.54, 2.16] | 8 | 1.57 [1.07, 1.75] | 7 |
| 26–30 | 2.73 [2.15, 3.10] | 8 | 1.75 [1.23, 2.07] | 6 |
| 30+ | 3.14 [2.69, 3.78] | 7 | 1.88 [1.48, 2.24] | 5 |

- **The pooled fit was wrong for both groups.** Against it, single-child homes sat at 0.74
  under 12 months and multi-child homes at 1.27–1.45.
- **Single-child homes rise more steeply.** Their false-token floor is lower, so real
  production shows sooner.

**CDI verbs, single-child homes, single-child fit** (0.0041 per adult token + 87 per hour of
child-labelled speech), observed / expected by CDI age:

| CDI age | unticked | ticked | children |
|---|---|---|---|
| <14 | 1.23 [1.10, 1.29] | – | 8 |
| 14–18 | 1.40 [1.26, 1.56] | 2.17 [1.82, 2.54] | 10 / 5 |
| 18–22 | 1.42 [1.19, 1.62] | 2.60 [2.00, 3.29] | 9 / 8 |
| 22–26 | 1.98 [1.74, 2.35] | 3.42 [2.57, 3.81] | 5 |
| 26+ | 2.20 [1.83, 2.88] | 3.90 [3.31, 4.33] | 7 |

- **Unticked verbs at 22+ months run at about twice the infant rate** with no other child
  in the home. Two readings remain: real productions the parent did not tick, or the ASR
  writing verbs over the child's other real words (which infants do not have). Batch 2 of
  the listening check separates them.
- **In multi-child homes** unticked verbs run at 2.3–3.8 times the single-child infant rate
  at every age, as expected if a sibling's verbs are counted.

**Can the classifier flag the other-child tokens?** (`23_sibling_flag.py`; coded clips in
multi-child homes, strata A to E.) Other-child speech in the VTC rerun overlapping the token:

| age | clips | other child, all clips | kept by "no other-child speech at the token" | other child among kept | target-child words kept |
|---|---|---|---|---|---|
| <14 mo | 67 | 29 (43%) | 49 (73%) | 17 (35%) | 9 of 13 |
| 26+ mo | 51 | 8 (16%) | 39 (76%) | 2 (5%) | 26 of 30 |

- **At 26+ months the flag helps** (AUC 0.83): it drops a quarter of the clips and leaves 5%
  other child. This rests on 8 other-child clips, and most strata were already selected on
  the rerun calling the token the key child.
- **Under 14 months it does not** (AUC 0.62): when the wearer is not talking, the classifier
  calls the sibling the key child.
- **Wider windows cost too much:** requiring no other-child speech within 60 s keeps 14% of
  clips.

**What this suggests.** Treat the 11 single-child homes as needing no speaker check. In the
12 multi-child homes, a second annotation round that judges only "target child or another
child" would purify the tokens; at the ages that matter the starting error is about 16%, and
the classifier flag can cut the work. For the Tolerance Principle the unit is the verb type,
so a few confirmed tokens per child and verb are enough.

### Aim 2: can BabAR's frame scores find regularised forms? (`14_kws_score.py`, `15_kws_summary.py`)

**Bottom line.** Not with this search. Regularised forms like "goed" are found no more often
at 30 months than under 12 months, relative to hits on the verb stem, and no more often in
children whose parents report overregularising. The positive control fails too: correct
regular pasts ("jumped") do not rise with age either. So the search is not sensitive to the
past-tense ending, and the result says nothing about how often children overregularise.

**Method.** Every segment the VTC rerun labels as the key child (331 hours) or another child
(95 hours) was searched, plus adult segments from one recording in ten (74 hours). The search
does not use the ASR transcript. For each keyword it finds the best alignment of the
keyword's phonemes to BabAR's frame scores, followed by a 0.2 s pause, and scores it against
BabAR's own best decode (0 = the decode contains the keyword; `test_kws_score.py` checks this
on synthetic input). A hit is a score of at least −τ per phoneme. Keywords, for 66 irregular
verbs with attested overregularisations: the stem, the regularised form, and decoys (the stem
plus b or g where the ending is d, p or k where it is t). The same for 38 regular verbs on the
CDI as a positive control.

**Key-child segments, τ = 1** (per 1,000 stem hits; child-level bootstrap 95%):

| age (months) | children | stem hits per hour | regularised | decoy | regularised − decoy | regular past − decoy (control) |
|---|---|---|---|---|---|---|
| <12 | 17 | 44 | 111 [82, 141] | 53 [40, 60] | 59 [28, 90] | 40 [−13, 82] |
| 12–18 | 22 | 65 | 143 [114, 169] | 56 [44, 66] | 87 [66, 107] | 51 [37, 64] |
| 18–22 | 22 | 77 | 103 [78, 128] | 37 [27, 47] | 66 [49, 83] | 48 [16, 80] |
| 22–26 | 15 | 115 | 77 [59, 99] | 29 [22, 40] | 47 [32, 67] | 40 [18, 56] |
| 26–30 | 14 | 134 | 75 [59, 95] | 30 [25, 35] | 45 [29, 66] | 56 [21, 85] |
| 30+ | 12 | 148 | 82 [74, 93] | 37 [31, 41] | 45 [38, 56] | 60 [40, 79] |

- **Stems are found.** Stem hits per hour rise 3.4 times with age (6 times at τ = 0.1), so the
  search does respond to children's words.
- **The excess over decoys is not a signal.** It is largest under 18 months and is the same
  size in adult and other-child segments. The decoys are not matched for how common the final
  consonant is (d and t are far more frequent than b, g, p and k), so the under-12-month rows
  are the better floor.
- **Near-exact matches (τ = 0.1) are too rare.** In 331 hours there are 30 regularised hits
  against 9.5 expected from decoys, 11 of them under 18 months, and only 19 regular pasts.
- **Looser matches (τ = 2)** give the same flat pattern at a higher floor.
- **Parent report.** 5 of 22 children have an overregularised form ticked on the CDI. At 22+
  months their excess is 43 [32, 61] per 1,000 stem hits against 49 [41, 64] for the other 12
  with recordings at that age.
- **Look-alikes remain.** The most-hit regularised forms include "eated", "putted", "hided"
  and "sitted", which sound like the stem plus "it" before a pause. The pause rule does not
  remove these.

**Limits.** One search configuration (0.2 s pause, no word-boundary check at the start of the
keyword, greedy-relative scores). Short stems also match inside longer words, which inflates
stem counts. Segments from the existing transcript's child labels were not searched, because
they overlap the rerun's.

**What this means.** The pre-stated signal test fails. Before any more search design, the
useful check is whether BabAR can hear the ending at all: take tokens the ASR transcribed as
a regular past and as the bare stem, and see whether the frame scores separate them.

## Audit of all child-labelled speech: sampling frame (`25_audit_frame.py`, `AUDIT.md`, 2026-12-01)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** The mission widened from verbs to all child-labelled speech. `AUDIT.md`
proposes two human-coded samples (560 single-word clips for precision, 200 ten-second
windows for recall). Nothing has been sampled yet; this section logs the frame counts the
design rests on.

**Frame.** 23 children, 12,374 recordings, 6,787,470 alphabetic ASR words. By transcript
label: female adult 3,795,910; unknown 916,170; key child 897,435; male adult 867,232; other
child 310,723.

**Key-child words by age and home.**

| Age (months) | Single-child: words (children) | Multi-child: words (children) |
|---|---|---|
| under 12 | 23,642 (8) | 29,710 (9) |
| 12–18 | 78,178 (10) | 176,068 (12) |
| 18–22 | 53,221 (10) | 75,705 (12) |
| 22–26 | 73,616 (8) | 47,245 (7) |
| 26–30 | 92,049 (8) | 24,799 (6) |
| 30+ | 203,370 (7) | 19,832 (5) |

**What the VTC rerun hears at those words** (within 0.25 s):

| Home | Other child at the word | Key child only | Adult only | No speech segment |
|---|---|---|---|---|
| Multi-child | 0.17–0.37, falling with age | 0.59–0.81 | 0.01–0.03 | 0.01–0.02 |
| Single-child | 0.00–0.02 | 0.89–0.97 | 0.01–0.08 | 0.00–0.02 |

**Other counts.**

- **Word types:** 14,370. The top 10 types are 23% of key-child words, the top 50 are 51%,
  the top 200 are 74%.
- **CDI words:** 64–72% of key-child words by band, on a rough match to checklist items.
- **Long tokens:** 5.7% of key-child words last more than 3 s.
- **ASR word score:** median 0.47 for key-child words against 0.66 for other labels.
- **ASR score against batch 1 codes:** AUC 0.65 at 26+ months (139 clips) and 0.54 under 14
  months (90 clips), for "target child said this word". BabAR support gave 0.71 and 0.58 on
  the same clips. Batch 1 was drawn in designed strata, so these are rough.

**Possible misses.**

- **Another label, key child in the rerun:** 613,599 words. Only 6.9% of them have no adult
  or other-child segment at the word as well.
- **No ASR token:** 16% of the rerun's key-child speech (53.8 of 331.1 hours), in 175,233
  segments with a median length of 0.9 s.

**Limits.** The frame script's private tables (`p2/audit_frame.csv.gz`,
`p2/audit_untranscribed.csv.gz`) stay on ccn2. The CDI match is by lowercase word form and
ignores multi-word items.

## The BabyView paper's hand annotations (`26_gold_rescore.py`, 2026-12-01)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** Three things came out of the paper's 2,242 hand-labelled utterances:

1. **The paper's Table 2 has precision and recall swapped.** Recomputing from the sheets
   reproduces its numbers with the two column names reversed.
2. **The 2024 pipeline's key-child labels were right 44% of the time at 18 months or less
   and 63% above.** Most errors were adults.
3. **With the coders' text, 2026.1 looks no better than 2024.** Under 18 months almost no
   word labelled as the key child is one the coders heard from that child (0.02). Above 18
   months it is about 0.4 in both pipelines, from only 5 to 7 children.
4. **Adults are the largest error at both ages,** which batch 1 could not see because its
   strata required a child voice.

**Source.** The paper (arXiv 2406.10447) had two coders label the speaker of each ASR
utterance in 30 s snippets, in two rounds kept in the lab Drive:

- **Round 1:** 1,947 utterances in 280 snippets from 25 children. 66 rows were added by the
  coders where one ASR utterance held two speakers.
- **Round 2:** 295 utterances in 31 snippets from 2 children aged 9 to 16 months.

Only the label and time columns were read; file names and text were not. Ages for round 1
come from the public sample list, matched to the sheet by snippet time and list order. Six
snippets could fall in either age group; assigning them the other way changes no figure
below by more than 0.01 at 18 months or less.

**The swap.** The public script (`transcriptions_benchmark/annotation_analysis.rmd` in
`babyview-project/babyview-dataset`) divides true positives by predicted and calls it recall,
and by actual and calls it precision. Recomputed, with the paper's figures beside them:

| Age | Speaker | Correct / classifier (precision) | Correct / human (recall) | Paper "precision" | Paper "recall" |
|---|---|---|---|---|---|
| 18 months or less | Adult | 0.79 | 0.66 | 0.66 | 0.79 |
| | Key child | 0.44 | 0.72 | 0.73 | 0.45 |
| | Other child | 0.38 | 0.63 | 0.63 | 0.39 |
| Over 18 months | Adult | 0.81 | 0.67 | 0.64 | 0.77 |
| | Key child | 0.63 | 0.78 | 0.76 | 0.62 |
| | Other child | 0.43 | 0.62 | 0.60 | 0.38 |

Overall agreement is 0.66, as in the paper. The older group's figures differ from the paper
by up to 0.04, probably from the age assignment.

**What the human heard when the 2024 pipeline said key child.**

| Age (months) | Utterances | Children | Key child | Other child | Adult | None |
|---|---|---|---|---|---|---|
| under 12 | 98 | 14 | 0.41 | 0.09 | 0.44 | 0.06 |
| 12–18 | 237 | 18 | 0.46 | 0.02 | 0.47 | 0.05 |
| 18–24 | 57 | 7 | 0.65 | 0.04 | 0.25 | 0.07 |
| 24 and over | 62 | 2 | 0.61 | 0.02 | 0.26 | 0.11 |
| **18 or less** | 335 | 25 | 0.44 [0.37, 0.53] | 0.04 | 0.46 | 0.05 |
| **over 18** | 119 | 7 | 0.63 [0.54, 0.77] | 0.03 | 0.25 | 0.09 |

Intervals resample children. Of the 302 utterances the coders gave to the key child, the
classifier labelled 223 key child, 37 adult, 17 other child and 25 nothing.

**The same snippets in 2026.1.** Old file names were mapped to 2026.1 video ids through the
Airtable export: 290 of 353 sampled snippets are in the release, and 209 snippets (1,385
utterance spans, 22 children) could be scored. Each 2026.1 word takes the human label of the
utterance span holding its midpoint; an utterance takes the majority label of its words.

| Age | Pipeline | Labelled key child | Precision | Recall | Errors: adult / other child / none |
|---|---|---|---|---|---|
| 18 months or less | 2024 | 184 | 0.45 [0.35, 0.58] | 0.72 [0.62, 0.82] | 0.45 / 0.02 / 0.05 |
| | 2026.1 | 57 | 0.33 [0.23, 0.44] | 0.16 [0.09, 0.22] | 0.42 / 0.16 / 0.05 |
| Over 18 months | 2024 | 92 | 0.62 [0.51, 0.79] | 0.81 [0.78, 0.89] | 0.21 / 0.03 / 0.10 |
| | 2026.1 | 55 | 0.65 [0.52, 0.88] | 0.51 [0.35, 0.70] | 0.11 / 0.04 / 0.15 |

- **Fewer child labels.** At 18 months or less, 2026.1 labels 57 of these utterances as the
  key child where the 2024 pipeline labelled 184.
- **Untranscribed child utterances.** Of the utterances the coders gave to the key child,
  2026.1 has no word at all in 80 of 116 at 18 months or less and 23 of 70 above. Many of
  these are probably babble that the 2024 ASR wrote words over, which this analysis cannot
  check without the text.
- **Word level.** Of single words 2026.1 labels as the key child, 0.18 [0.10, 0.26] fall in
  utterances the coders gave to the key child at 18 months or less (168 words) and 0.56
  [0.49, 0.82] above (150 words).
- **Alignment check.** Of 4,130 words 2026.1 places inside utterances the coders gave to an
  adult, 86% carry an adult label, 3% key child and 10% none.

**Why this does not settle 2026.1's precision.**

- **The reference labels utterances, not words.** The 2024 utterance spans are coarse (often
  whole seconds) and abut. A real child word between two adult utterances falls inside an
  adult span. The 3% of words in adult spans that 2026.1 calls key child are 124 words, which
  is most of the "adult" error in the word-level figure.
- **Few older children.** 6 children over 18 months, 2 over 24.
- **Disagrees with batch 1 on adults.** Our own listening check found adults behind 2–8% of
  child-labelled verb tokens; this reference suggests 11–42%. The two differ in unit, filter,
  children and word class, so neither is yet an estimate for all child speech.

**Limits.** The coders' "none" label is not defined in the sheet.

### Content: did the key child say the word? (`27_gold_content.py`, `gold_io.py`)

**Method.** Mike put the Drive exports on ccn2, so the text columns could be scored there
without being read into an AI session. Coders wrote `[babble]`, `[cry]` and the like for child
sounds that are not words. Every ASR word in a stretch the pipeline labels as the key child
is put in one class:

- **Correct:** the coder's text for a key-child utterance contains the word.
- **Adult said it / other child said it:** the coder's text for that speaker contains it.
- **In adult speech / in other child speech:** the word lies inside that speaker's utterance
  but is not in its text. This is ambiguous: a misheard word, or a child sound with no row.
- **Babble:** key child, but the coder heard no words.
- **Wrong word:** the key child said words, but not this one.
- **No speaker:** the coder marked none.

Words match by identity, each coder word used once. A 2024 word can match only its own
utterance. A 2026.1 word can match a coder row within 1.5 s; 0.5 s and 3 s change no share by
more than 0.06. 2026.1 words outside every coded utterance cannot be scored and are left out.
Round 1 only: all but 39 round 2 rows failed to match the sample list by file name.

**Words labelled as the key child.**

| Age | Pipeline | Words (children) | Correct | Adult said it | In adult speech | Other child (said / in) | No speaker | Babble | Wrong word |
|---|---|---|---|---|---|---|---|---|---|
| 18 months or less | 2024 | 971 (23) | 0.10 [0.06, 0.15] | 0.40 | 0.15 | 0.04 / 0.03 | 0.05 | 0.20 | 0.03 |
| | 2026.1 | 210 (22) | 0.02 [0.00, 0.05] | 0.33 | 0.28 | 0.13 / 0.09 | 0.02 | 0.09 | 0.04 |
| Over 18 months | 2024 | 357 (7) | 0.37 [0.11, 0.44] | 0.22 | 0.08 | 0.02 / 0.00 | 0.07 | 0.10 | 0.15 |
| | 2026.1 | 160 (5) | 0.39 [0.00, 0.47] | 0.24 | 0.07 | 0.02 / 0.00 | 0.04 | 0.04 | 0.20 |

The 2024 rows use all snippets; restricted to the snippets that are in 2026.1 they change by
0.02 at most. 2026.1 has 126 and 41 more key-child words in these snippets that lie outside
every coded utterance. In total it labels 537 words as the key child where the 2024 pipeline
labelled 1,070.

**Words the coders heard from the key child.**

| Age | Coder words | Pipeline | Transcribed, labelled key child | Transcribed, other label | Not transcribed |
|---|---|---|---|---|---|
| 18 months or less | 106 | 2024 | 0.71 | 0.18 | 0.11 |
| | | 2026.1 | 0.05 | 0.32 | 0.63 |
| Over 18 months | 180 | 2024 | 0.56 | 0.15 | 0.29 |
| | | 2026.1 | 0.35 | 0.08 | 0.57 |

**Checks.**

- **Adult words agree.** Of 4,322 scorable words 2026.1 labels as adult, 83% are in the
  coder's text for an adult and 1% in the text for the key child. So the two transcripts line
  up in time and the matching works.
- **The earlier snippet match was right.** The time-and-order match used before the text
  arrived picked the right snippet for all 1,825 rows it kept.
- **Half of the coders' key-child utterances have no words.** 139 of 285; 63% at 18 months or
  less and 21% above.

**Reading.**

- **Under 18 months the child labels are almost all false in both pipelines.** That supports
  treating infant recordings as a measure of the false-token rate.
- **Above 18 months about 0.4 of labelled words are right, but this is not an estimate we can
  use.** It rests on 5 to 7 children, mostly aged 18 to 24 months; the interval for 2026.1
  runs from 0.00 to 0.47.
- **Adult speech is the main error.** About a quarter of key-child words above 18 months are
  words the coders transcribed from an adult. Batch 1 found 2–8% because strata A to D
  required a child voice in the classifier rerun; it never measured unfiltered labels.
- **2026.1 writes fewer words over babble** (0.04–0.09 against 0.10–0.20), and labels half as
  many words as the key child.

**Limits.**

- **Exact-word matching.** A spelling variant ("doggy" for "doggie") counts as a wrong word
  and as not transcribed. So "correct" and 2026.1's recall are lower bounds.
- **The reference leans towards the 2024 ASR.** Coders corrected its output, so its recall is
  flattered and 2026.1's is not.
- **Chance matches.** A child who says a word an adult said within 1.5 s can be counted as
  "adult said it".
- **Speech with no row.** Coders saw only what the 2024 ASR transcribed.

### Gemini 4 Argon on the same snippets (`28_gold_items.py`, `29_gold_argon.py`, `30_gold_argon_score.py`, `run_gold_argon.sh`, 2026-12-01)

**Correction (2026-12-02).** The over-18-month rows below are close to a single child: one
child supplies 81% of the coders' key-child words and 57 of the 61 true tokens. See "How much
rests on one child" at the end of this file before using them.

**Bottom line.** Argon helps above 18 months in both roles, and helps almost nothing below.

- **As a blind transcriber** it gets 0.54 of its key-child words right above 18 months,
  against 0.39 for 2026.1, and finds more of the coders' key-child words (0.52 against 0.35).
- **As a verifier** of 2026.1's key-child words it separates true from false with an AUC of
  0.81 to 0.86. Keeping words it gives 50 or more raises the true share from 0.39 to about
  0.65 and keeps about 80% of the true words.
- **Longer context did not help,** and the informed prompt helped a little as a verifier and
  not at all as a transcriber.
- **It still cannot tell a sibling from the wearer.**

All of this rests on 4 or 5 children above 18 months, so it is a guide for choosing a setup
and not an estimate of accuracy.

**Method.** 229 snippets have audio in 2026.1. Argon was told nothing about age, the
pipeline's speaker labels or the coders' text. Mike approved Vertex for further annotation on
2026-12-01. About 2,500 calls in six conditions:

- **Transcriber:** the 30 s snippet, no transcript. Argon returns utterances with times,
  speaker and kind (words, babble, vocal). Scored like the pipelines in the section above.
- **Verifier, 30 s:** the snippet plus a numbered list of words with times, one call per
  snippet. Per word: who spoke, whether the word was said, and a 0–100 confidence that the
  target child said it.
- **Verifier, 3 s:** the same question for one word with 3 s either side.
- **Prompts:** plain (who the target child is), or informed (the target child's voice is
  closest to the microphone; what young children's words and non-words sound like; the two
  usual mistakes of automatic transcripts).

Verifier items are the 532 words 2026.1 labels as the key child (367 scorable, 66 true) plus
300 adult-labelled controls.

**Transcriber: words given to the key child.**

| Age | System | Words (children) | Correct | Adult (said / in) | Other child (said / in) | Babble | Wrong word | Coder key-child words found |
|---|---|---|---|---|---|---|---|---|
| 18 months or less | 2026.1 | 210 (22) | 0.02 | 0.33 / 0.28 | 0.13 / 0.09 | 0.09 | 0.04 | 0.05 |
| | Argon, plain | 111 (10) | 0.05 [0.01, 0.18] | 0.13 / 0.16 | 0.32 / 0.24 | 0.02 | 0.04 | 0.06 |
| | Argon, informed | 98 (9) | 0.05 [0.00, 0.16] | 0.16 / 0.17 | 0.29 / 0.19 | 0.04 | 0.05 | 0.05 |
| Over 18 months | 2026.1 | 160 (5) | 0.39 [0.00, 0.47] | 0.24 / 0.07 | 0.02 / 0.00 | 0.04 | 0.20 | 0.35 |
| | Argon, plain | 175 (4) | 0.54 [0.00, 0.60] | 0.09 / 0.07 | 0.03 / 0.00 | 0.01 | 0.26 | 0.52 |
| | Argon, informed | 170 (4) | 0.40 [0.10, 0.45] | 0.15 / 0.08 | 0.04 / 0.01 | 0.04 | 0.30 | 0.38 |

At 18 months or less Argon marked 432 of the 493 utterances it gave to the target child as
babble or other vocal sounds (plain prompt). A 3 s matching tolerance changes no share by more
than 0.03.

**Verifier, over 18 months** (157 scorable words, 61 true).

| Context | Prompt | AUC | Kept at 50+ | True among kept | True words kept |
|---|---|---|---|---|---|
| 30 s | plain | 0.81 [0.77, 0.82] | 71 | 0.65 | 0.75 |
| 30 s | informed | 0.84 [0.73, 0.84] | 79 | 0.62 | 0.80 |
| 3 s | plain | 0.84 [0.68, 0.86] | 80 | 0.65 | 0.85 |
| 3 s | informed | 0.86 [0.78, 0.86] | 78 | 0.67 | 0.85 |

At 18 months or less only 5 of 210 scorable words are true; Argon keeps 35 to 56, of which
0.07 to 0.11 are true.

**Share Argon accepts (50+), by what the coders heard.**

| Coders | Words | 30 s plain | 30 s informed | 3 s plain | 3 s informed |
|---|---|---|---|---|---|
| Key child said it | 66 | 0.76 | 0.80 | 0.83 | 0.85 |
| Adult said it | 107 | 0.20 | 0.17 | 0.17 | 0.18 |
| In adult speech | 68 | 0.12 | 0.10 | 0.12 | 0.10 |
| Other child said it | 30 | 0.87 | 0.43 | 0.53 | 0.47 |
| In other child speech | 19 | 0.58 | 0.53 | 0.42 | 0.37 |
| Babble | 25 | 0.16 | 0.08 | 0.20 | 0.12 |
| Wrong word | 41 | 0.10 | 0.27 | 0.20 | 0.10 |
| Outside coded speech | 165 | 0.21 | 0.16 | 0.25 | 0.20 |
| Adult-labelled controls | 300 | 0.01 | 0.01 | 0.02 | 0.02 |

**Comparisons on the same words** (difference in AUC, children resampled).

- **Informed minus plain:** +0.032 [−0.010, +0.060] at 30 s; +0.022 [+0.005, +0.062] at 3 s.
- **30 s minus 3 s:** −0.028 [−0.268, +0.047] plain; −0.019 [−0.233, +0.001] informed.

**Reading.**

- **Siblings.** Of 49 words the coders gave to another child, Argon named the key child as
  speaker for 28 to 41. The informed prompt's closest-voice cue halved acceptance of sibling
  words in the 30 s context and did little at 3 s.
- **Adults.** Argon often names the key child as the speaker at words the coders gave to an
  adult (68 to 79 of 175), yet gives those words low confidence. The child may be
  vocalising over the adult; the confidence answer is the useful one.
- **Context.** The 30 s verifier also answers about several words in one call, so context
  length and batching are confounded here.

**Limits.** The reference's limits above all apply: exact-word matching, few older children,
and speech the coders had no row for. The prompts were tried on this set, so a fresh
human-coded sample is needed to test whichever setup is chosen.

## Human codes for batch 2: ticked and unticked CDI verbs (`31_batch2_checks.py`, 2026-12-01)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** Batch 2 is the first human-coded sample of child-labelled tokens with no
child-voice filter. At 22 months and older, for CDI verbs:

- **The speaker is usually right.** The target child is speaking in 0.84 [0.75, 0.92] of clips.
- **The word is right in half.** The target child says the verb in 0.50 [0.39, 0.62].
- **Parents miss verbs.** For verbs the parent did not tick, the child really says the verb in
  0.43 of clips, and in at least one clip for 26 of 51 child-verb pairs.

**Sample.** 100 clips from 14 children (6 in multi-child homes), 39 verbs: 60 tokens of
unticked verbs and 40 of ticked verbs, at most 2 per child and verb. One coder, the same as
batch 1, so there is still no measure of agreement between coders. Only the code columns were
read. The coder's `OTHER_CHI` was read as `OTHER_CHILD`.

**What each clip was.**

| | Clips | Target-child word | Target child, no word | Target child, other word | Other child | Adult |
|---|---|---|---|---|---|---|
| Unticked | 60 | 0.43 [0.32, 0.56] | 0.27 | 0.12 | 0.10 | 0.08 |
| Ticked | 40 | 0.60 [0.45, 0.74] | 0.15 | 0.12 | 0.08 | 0.05 |
| All | 100 | 0.50 [0.39, 0.62] | 0.22 | 0.12 | 0.09 | 0.07 |

"Target-child word" counts a partial match; with exact matches only it is 0.33 and 0.52.
Unticked minus ticked is −0.17 [−0.37, 0.01], children resampled.

**By age and home.**

| Group | Clips (children) | Target child speaking | Other child | Adult | Target-child word |
|---|---|---|---|---|---|
| 22–26 months | 43 (10) | 0.74 | 0.14 | 0.12 | 0.35 [0.22, 0.50] |
| 26–30 months | 29 (10) | 0.86 | 0.10 | 0.03 | 0.48 [0.31, 0.66] |
| 30 months and over | 25 (8) | 1.00 | 0.00 | 0.00 | 0.80 [0.61, 0.91] |
| Single-child homes | 66 (8) | 0.91 | 0.02 | 0.08 | 0.50 [0.38, 0.62] |
| Multi-child homes | 34 (6) | 0.71 | 0.24 | 0.06 | 0.50 [0.34, 0.66] |

**Parent report.**

- **Unticked verbs confirmed:** 26 of 51 child-verb pairs have at least one clip where the
  coder heard the target child say the verb; 11 of 14 children have at least one such verb.
- **Timing does not explain it:** 0.42 confirmed when the recording is within a month of the
  CDI (36 clips), 0.46 later (24).

**The classifier rerun at the token.**

- **Adult segment at the token** (9 clips): an adult in 0.44, against 0.03 without (91).
- **No key-child segment at the token** (9 clips): another child in 0.33, against 0.07 with.

**Argon against the coder on these clips.** Sensitivity 0.92, specificity 0.74, precision
0.78, kappa 0.66 for "target-child word". Its 13 false alarms were 4 other-child, 3 adult and
6 target-child clips with no word or another word.

**Reading.**

- **At these ages content is the larger error.** A third of clips are the right child with
  the wrong word or no word; 16% are the wrong speaker.
- **Accuracy rises steeply with age,** as the base-rate account predicts. The verb model in
  single-child homes implied 0.46, 0.63 and 0.68 real at 22–26, 26–30 and 30+ months.
- **It fits the paper's annotations.** Those gave about 0.4 at 18 to 24 months.
- **Sibling speech is confined to multi-child homes** (0.24 against 0.02).

**Limits.** Verbs on the CDI checklist only, and only verbs with a child-labelled token. One
coder. The age bands hold 25 to 43 clips each.

## How much rests on one child, and what the F scores mean (`32_child_variation.py`, 2026-12-02)

*Drafted with Claude Opus 5.5; not yet reviewed by a human.*

**Bottom line.** The paper snippets cannot rank systems above 18 months, because nearly all
the evidence is one child. Listening batch 2 (14 children) is the better evidence, and there
Argon as a judge beats accepting every token at each age.

**Over 18 months, paper snippets** (6 children; one has 81% of the 180 coder key-child words).

| System | P | R | F1 | F1, children resampled | F1, leaving one child out |
|---|---|---|---|---|---|
| 2026.1 | 0.39 | 0.35 | 0.37 | 0.00–0.44 | 0.11–0.42 |
| Argon transcriber, plain | 0.54 | 0.52 | 0.53 | 0.00–0.60 | 0.22–0.59 |
| Argon transcriber, informed | 0.40 | 0.38 | 0.39 | 0.18–0.43 | 0.22–0.42 |

Argon filters on 2026.1's words: judge F1 0.70–0.75 over four set-ups (accepting every token
gives 0.56), and end-to-end F1 0.37–0.40 (no filter: 0.36). 57 of the 61 true tokens are from
one child.

**Listening batch 2, Argon as judge** (100 clips, 14 children, largest has 12%).

| Age | Clips (children) | True | P | R | F1 | F1, accept all |
|---|---|---|---|---|---|---|
| 22–26 | 43 (10) | 0.35 | 0.64 | 0.93 | 0.76 | 0.52 |
| 26–30 | 29 (10) | 0.48 | 0.75 | 0.86 | 0.80 | 0.65 |
| 30+ | 25 (8) | 0.80 | 0.95 | 1.00 | 0.98 | 0.89 |
| All | 100 (14) | 0.50 | 0.78 [0.70, 0.85] | 0.92 | 0.84 [0.78, 0.89] | 0.67 |

R here is recall among words already labelled as the child, not of everything the child said.
One coder, CDI verbs only, at most 2 clips per child and verb.

**Under 18 months.** Real words are rare and concentrated: coders heard 40 words from 14
children under 12 months (3 children have 95%; 10 have none) and 66 words from 16 children at
12–18 months (3 children have 88%; 10 have none). Each child was sampled for a few 30 s
snippets, so a zero does not show that a child says nothing. CDI words produced at 12–15
months: median 7, quartiles 2 and 12, max 34; at 15–18 months: median 18, quartiles 7 and 25,
max 120.

## Batch 4 drawn (`33_batch4_pool.py`, `34_batch4_draw.py`, plan in `AUDIT.md`, 2026-12-02)

*Drafted with Claude Opus 5.5; not yet reviewed by a human.*

**Bottom line.** 377 clips and 40 windows are drawn and were uploaded to the Stanford Drive
folder on 2026-12-02 as FLAC (20 zips, 78 MB, checked to decode identically). Not coded yet. Batch 3 was never coded; its nine files are in the Drive trash and its section is
out of the instructions doc.

| Part | Clips | Children |
|---|---|---|
| Main, 18–22 / 22–26 / 26–30 / 30+ months | 60 each, 240 in all | 22 / 15 / 14 / 12 |
| 12–18 months, Argon-accepted | 137 | 22 (up to 7 each; 16 children have all 7) |
| Windows, 18+ months | 40 (8 with child speech, 2 without, per band) | up to 2 per child per band |

75 clips and 8 windows are double-coded. Six windows have no listed words, as they should.

**Argon.** 2,440 calls with no errors; 2.36 million tokens in and 0.17 million out. It accepts
15% of the 2,200 random words at 12–18 months, from 1% to 38% by child (quartiles 6%, 14%,
23%). In the random 18+ clips it accepts 32%, 38%, 45% and 55% from the youngest band up.
These are Argon's answers, not checked against a coder yet.

**Audio size:** 146 MB as WAV, 78 MB as FLAC.

## Pilot for the full judge pass: model, cost and speed (`35_judge_scale.py`, `36_judge_pilot_score.py`, `run_judge_pilot.sh`, 2026-12-07)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** Gemini 4 Argon is the right model for judging, and sending eight words per
call makes the full pass cheap: about $1,900 for the 1,044,814 child-labelled words of all 51
children, at list price. Nothing has been run at scale.

**Why now.** The lab's Gemini credits expire on 2027-01-30. Outputs are kept; validation
follows when batch 4 is coded. Settings are those fixed in `AUDIT.md`.

**Models.** Argon is one of Google's two top-priced "frontier" Gemini 4 models, not the
cheap tier. Each model judged the 349 clips a human has coded (3 s either side, informed
prompt, accept at 50). Batch 2 is the fair test: 100 clips with no child-voice filter, half of
them true, where accepting every word gives F1 0.67.

| Model, words per call | Batch 2: P | R | F1 | AUC | All 349: F1 | Tokens per word, in / out | Full pass, list price |
|---|---|---|---|---|---|---|---|
| Argon, 1 | 0.89 | 0.84 | 0.87 [0.76, 0.94] | 0.93 | 0.82 | 968 / 71 | $5,540 |
| Argon, 8 | 0.87 | 0.92 | 0.89 [0.83, 0.96] | 0.93 | 0.84 | 294 / 33 | $1,920 |
| Neon, 1 | 0.88 | 0.86 | 0.87 [0.80, 0.93] | 0.92 | 0.83 | 971 / 1,280 | $23,100 |
| 3.8 Flash, 1 | 0.79 | 0.74 | 0.76 [0.69, 0.82] | 0.84 | 0.73 | 813 / 582 | $2,920 |

- **Argon is cheapest in practice** because it barely reasons before answering (22 tokens per
  word, against 1,236 for Neon and 530 for 3.8 Flash). Output tokens cost five times input.
- **Eight words per call loses nothing** here and cuts cost by two thirds, because the
  instructions are no longer repeated for every word.
- **Hydrogen, Carbon and 3.5 Transcribe are blocked** by the university's Google Cloud policy
  on allowed models, so they are untested.
- Batch mode halves these prices but needs the audio in a cloud bucket.

Prices are Vertex list prices per million tokens on 2026-12-07, global endpoint: Argon $4 in,
$20 out (doubled on 2026-12-01 when a launch discount ended); Neon $3, $15; 3.8 Flash $0.75,
$3.75 until 2026-12-31.

**Speed, Argon, one word per call, from one process on ccn2.**

| Parallel calls | Words per minute | Median wait per call | Retries | Failures |
|---|---|---|---|---|
| 16 | 101 | 3.9 s | 1 | 0 |
| 64 | 613 | 4.1 s | 0 | 0 |
| 160 | 698 | 7.4 s | 1 | 0 |

One process stops gaining past about 64 calls. With eight words per call, 12 parallel calls
already gave 650 words per minute. Cutting the audio takes 0.1 s per word. The work is waiting
on Google, so one machine is enough and the audio stays on ccn2.

**Transcribing instead of judging.** Argon on 40 thirty-second snippets used 1,370 tokens in
and 467 out each: $1.78 per hour of audio, or about $3,800 for the 2,128 hours (a lower bound)
of the 23 children with CDIs.

**Limits.** Batch 2 is 100 clips of CDI verbs from 14 children, coded by one person. The
eight-per-call result is from 44 calls. Speed was measured for a few minutes, not hours.

## Second coder: agreement, and a first look at batch 4 (`37_second_coder.py`, 2026-12-07)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

The second coder (AE) finished all double-code rows: 51 clips of batch 1, 27 of batch 2, and
75 clips and 8 windows of batch 4. The first coder's batch 4 sheets were still empty on
2026-12-07, so batch 4 is scored here from the second coder alone. Only categorical columns
were read. "Target-child word" is defined as before; `CHILD_UNSURE` counts as not the target
child (strict) unless marked lenient.

**The coders agree (batches 1 and 2, 78 clips).**

| | batch 1 (51) | batch 2 (27) | both (78) |
|---|---|---|---|
| target-child word: agreement | 92% | 93% | 92% |
| kappa [95% bootstrap] | 0.83 [0.67, 0.96] | 0.85 [0.62, 1.00] | 0.84 [0.72, 0.95] |
| target child speaking: agreement, kappa | 92%, 0.79 | 96%, 0.65 | 94%, 0.79 |

This passes the plan's mark (kappa of at least 0.6). All 6 disagreements run one way: coder 1
says yes, coder 2 says no (47% vs 40% yes). Three are word against babble, two are who is
speaking, one is whether the word matches. Scoring coder 2 against coder 1 as if coder 2 were
a system gives precision 1.00, recall 0.84, F1 0.91. That is the ceiling for any system's F1
against one coder.

**The judge's F1 depends on whose codes are the truth.** Argon (8 words per call) on the same
78 clips: F1 0.84 against coder 1 (accept-all 0.64), 0.77 against coder 2 (accept-all 0.57).
The judge accepts 5 of the 6 disputed clips. The gap between coders (0.07) is as large as the
gaps between judge models in the pilot.

**Batch 4, 18 months and over (45 unfiltered child-labelled words, 18 children).**

- Target-child word: 33% [21%, 48%] (lenient 36%); the target child is speaking in 73%.
  The rest: target child but not that word 40%, adult 11%, other child 7%, a child but unsure
  which 7%, media 2%.
- By age band: 20% (18-22, n 10), 10% (22-26, n 10), 31% (26-30, n 13), 67% (30+, n 12).
- Argon judge at 50: precision 0.87, recall 0.87, F1 0.87 [0.70, 0.97 over children], against
  accept-all 0.50. AUC 0.97. It keeps 33% of words. Its 2 false accepts are another child and
  a child the coder could not place.
- Other signals are weak on their own: ASR word score AUC 0.70, rerun key-child at the word
  0.53, no other child at the word 0.57.

**Batch 4, 12-18 months (30 words the judge accepted, 17 children).** Target-child word 60%
[42%, 75%] (lenient 67%). Judge confidence does not separate them further (AUC 0.61; 27 of 30
are at 90 or more). Per child the double-coded subset has 1 to 5 clips, too few for the
per-child rule; that needs the first coder's full set.

**Another child in the clip.** The coder heard another child (yes or unsure) in 14 of 75 clips,
all in homes the detector calls multi-child and none of 32 in single-child homes. None of those
14 clips is a target-child word, against 54% of the other 61. The judge's own speaker label
does not carry this: it calls 4 of 5 other-child clips and 5 of 7 unsure-child clips the target
child.

**Windows (8 of 40).** Target-child words were heard in 3 windows: 12 words, 8 in the
transcript and 4 missing. Too few to estimate recall.

**Limits.** One coder for batch 4 so far, 45 and 30 clips; band estimates rest on 10 to 13
clips each. Coder 2 is the stricter coder, so these batch 4 rates may be a little lower than
coder 1's will be.

## Pilot: asking the judge whether another child is audible (`38_other_child_pilot.py`, `run_other_pilot.sh`, 2026-12-07)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Result: the extra question does not help, so the judge prompt stays as it is.** The second
coder's "another child in the clip" marks clips that are never a target-child word (0 of 14),
so we asked Argon the same thing: a 0-100 score that a child other than the target child can
be heard anywhere in the clip (`35_judge_scale.py --ask-other`). Three runs over all 377 batch 4
clips, 8 words per call, no failed calls: the current prompt, the prompt with the extra question,
and the extra question with 5 s of context each side (what the coders heard) instead of 3 s.
Truth is the second coder's 75 clips.

| | current prompt | + question | + question, 5 s context |
|---|---|---|---|
| cost per 1,000 words; full pass of 1.05M words | $1.85; $1,940 | $2.05; $2,150 | $2.47; $2,600 |
| finds the coder's 10 "another child" clips (score 50+) | - | 3 of 10 (7 flagged) | 4 of 10 (11 flagged) |
| AUC for coder YES / YES or UNSURE | - | 0.63 / 0.73 | 0.70 / 0.76 |
| 18+ months (45): precision, recall, F1 | 0.76, 0.87, 0.81 | 0.71, 0.80, 0.75 | 0.71, 0.80, 0.75 |
| under 18 months (30): accepted, real | 28, 61% | 24, 58% | 25, 68% |

- **Argon mostly does not hear the other child.** Its median score on the clips where the coder
  heard one is 5 (3 s) or 17.5 (5 s) out of 100.
- **As a filter it removes almost nothing that matters.** Of the judge-accepted clips that are
  not target-child words, the flag catches 1 of 15 (3 s) or 2 of 13 (5 s), and it also flags
  1 or 2 real ones.
- **The score is not noise.** Over all 377 clips it flags 14% in multi-child homes and 1% in
  single-child homes, and 27% against 5% where the rerun detector hears another child at the
  word. It is just too insensitive to use.

**Side finding: the judge's decisions move between runs.** On the 240 unselected clips at 18+
months, the accept/reject decision is the same in 90% of clips between the pool run (1 word per
call) and the current prompt at 8 per call, 93% with and without the extra question, and 89%
between 3 s and 5 s of context. Answers are nearly all extreme (4-8% fall between 20 and 80), so
these are flips, not wobble at the cut-off. On the 45 coded clips the four runs give F1 0.87,
0.81, 0.75 and 0.75; the differences are 1 to 3 clips. Combining runs (mean, or all must accept)
does not beat a single run here (F1 0.76 to 0.81; under 18 months 63-68% real).

**Limits.** 75 clips from one coder, with 10 "another child" clips; the 18+ comparison rests on
15 real words. The under-18 clips were chosen because the pool run accepted them, so that run's
30 of 30 is by construction.

## 2026.2 transcripts: coverage, the speaker-rule fix, and the judge frame (`39_frame_2026_2.py`, `40_relabel_check.py`, `run_relabel_check.sh`, 2026-12-09)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Result: the new transcripts are complete and in the 2026.1 format, and the whole-release
judge frame is 1.84M key-child words (about $3,400 for one Argon pass, up from $1,940 for
2026.1 alone). The pipeline's speaker rule was fixed between releases; at 18+ months the fix
swaps one poor 6% of key-child words for another and leaves the share the judge accepts
unchanged (46%).** The audio for the new recordings is not on ccn2 (archived to Oak), so the
judge has not been run on them yet.

**Coverage.** The transcription pipeline (tanawm) wrote
`/data2/tanawm/bv2026.2/transcription/fixed/merged_transcripts_parsed.csv`: same 21 columns as
2026.1's table, 4.27M words, 9,030 recordings, 27 children, 1,283 h. It covers 9,030 of the
9,040 recordings that are new in the 2026.2 index (the other 10 total 0.4 h), none outside the
index and none already in 2026.1. With 2026.1 (16,008 of 16,306 transcribed, 2,667 of 2,701 h)
the release has transcripts for 25,038 of 25,346 recordings, 3,950 of 3,984 h. Words per hour
(3,095 old, 3,311 new) and mean ASR score (0.553, 0.550) match, so nothing suggests different
ASR settings. Key-child words per hour are higher in the new part at 12-22 months (435 against
289 at 12-18; 477 against 384 at 18-22) and similar or higher above; the new part has 5
children at 12-18 months against 43, so this may be the children and not the pipeline.

**The speaker-rule fix.** A word takes the voice type of the detector segment that overlaps it
most. Up to 2026.1 the overlap was miscomputed as 0, so a word touching two segments took
whichever sorted first (`bvtx/align.py`). The new transcripts use the fixed rule, and the
pipeline relabelled 2026.1 the same way
(`/data2/tanawm/bv2026.1/relabel/fixed/merged_transcripts_parsed_2026.1.csv`; only `speaker`
differs from the release table). In 2026.1:

- 2.9% of 8.26M alphabetic words change label.
- Key child: 1,109,251 before, 1,122,540 after. 81,504 lose the label (7.3% of the old set; 72%
  go to adult female, 14% adult male, 14% other child) and 94,793 gain it (8.4% of the new set).
- 93.6% of the earlier judge frame (1.04M words) and 355 of the 377 batch 4 clips (94%) are
  still key-child words. Batches 1, 2 and 4 therefore still describe 92-94% of the fixed
  labels; none of them sampled the gained words.

**Are the gained words good or bad? (judge only.)** 400 words each of kept, gained and lost, at
18+ months in 2026.1 (638,014 / 38,235 / 37,792 in the frame; 31 children drawn), Argon with
the full-pass settings, 1,200 words, no failed calls, $2.24:

| group | judge accepts | judge hears the target child speaking |
|---|---|---|
| kept (400) | 48% [43, 53] | 80% |
| gained by the fix (400) | 19% [16, 23] | 37% |
| lost by the fix (400) | 22% [19, 27] | 37% |

- **The fix is neutral for us.** The share of the whole key-child frame that the judge accepts
  is 46.3% under the old labels and 46.1% under the fixed ones, and the number of accepted words
  is the same (463 against 462 per 1,000 old-frame words).
- **Words on a boundary between two speakers are poor under either rule**: about 1 in 5 accepted
  against 1 in 2, and the judge hears an adult in 6 of 10. They are 6% of the frame at 18+.
- The judge is not truth (F1 0.75-0.87 against one coder), so these shares are relative. No
  human has coded a gained word.

**Frame for the full pass** (`judge/frame_2026_2.csv.gz`, private): key-child words under the
fixed labels in both tables, alphabetic, with times, 3 s or shorter, in the 2026.2 index, with
the same item ids as before. 1,839,064 words, 51 children, 24,602 recordings; 977,684 were in
the earlier frame.

| age (months) | 2026.1 words (children) | new words (children) | cost at $1.85 per 1,000 |
|---|---|---|---|
| under 12 | 65,510 (30) | 0 | $121 |
| 12-18 | 304,727 (43) | 61,333 (5) | $677 |
| 18-22 | 164,057 (33) | 182,880 (13) | $642 |
| 22-26 | 144,597 (22) | 185,725 (13) | $611 |
| 26-30 | 120,705 (19) | 40,842 (4) | $299 |
| 30+ | 246,890 (15) | 321,788 (12) | $1,052 |
| all | 1,046,486 | 792,568 | $3,402 |

(10 further words have no age in the registry.)

18+ months only: 1,407,484 words, about $2,600. 12+ months: 1,773,544 words, about $3,280.
Audio is on ccn2 for the 2026.1 part only (57% of the frame).

**Limits.** The relabelled 2026.1 table and the new table sit in the pipeline's working folders,
not in the shared release tree, which has no transcripts yet; if the released tables differ, the
frame must be rebuilt. The judge check is 400 words per group from one run, and the judge's
decisions move by about 10% of words between runs. Ages come from the registry's recording date
and rounded birth date.

## Full judge pass over 2026.2: where things live, clean-up, smoke tests, launch (2026-12-09)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Status: the full pass (all ages, 1,839,064 words, estimate $3,400) was launched at 14:24 on
2026-12-09 after the tests and smoke runs below passed. It ended at 17:55 the same day; results
are in the next section.**

**Where things live.**
- *Annotations.* The lab guide (`bv-annotations/docs/gemini-annotation.md`, section 5) puts a
  layer in `/ccn2b/dataset/babyview/<release>/outputs/annotations/<layer>/` with a README and
  MANIFEST entries, as 2026.1 does for `referent` and `language`. So this layer belongs in
  `2026.2/outputs/annotations/child_speech/`. That `outputs/` folder is not writable by us
  (owner achandr2, no transcripts or annotations in it yet), so the pass runs in private scratch
  (`judge/full_2026_2/`) and is landed later.
- *Code.* The production runner now lives in `babyview-project/bv-annotations`, `child_speech/`
  (pull request 1): `judge_child_speech.py` (frame, run, consolidate), 18 tests, `run_release.sh`,
  README. It is a port of `35_judge_scale.py` with the prompt unchanged. New over the old runner:
  audio roots and release index as arguments, a spend cap, a stop when half of the last 200 calls
  fail, a per-call log without ids, shards for several processes, a parquet consolidation.
  Validation and analysis stay in this repo.
- *Audio.* The new recordings' mp3s exist only on Oak. Oak delivered 0.5-0.65 MB/s to ccn2 by
  rsync or sftp, on one stream or four (about 33 h for 74 GB), while ccn2's network and disk
  were idle. So the judge uses a working copy re-extracted from the source mp4s with the
  pipeline's recipe (`extract_mp3_work.sh`; 16 processes, about 1.1 recordings per second). On
  3 recordings the re-extracted and Oak files have the same byte and sample counts but are not
  identical (largest sample difference 4-5% of full scale, correlation 0.99996-0.99998): a
  different encoder build. The slow Oak copy continues into `2026.2/mp3/`
  (`sync_mp3_2026_2.sh`) so the release tree gets the canonical files.

**Smoke tests** (all Argon, 8 words per call, 3 s context; $24.92 in all).

| test | result |
|---|---|
| unit tests (fake model, fake audio) | 18 of 18 pass; one caught a real bug (shard checkpoints listed with the call logs) |
| spend cap and resume, 1,200 words (`smoke_2026_2_1_cap_resume.sh`) | cap of $1 stopped the run at $1.71 (in-flight calls finish, so at most one call per worker over); rerun judged the remaining 288; third run had nothing to do |
| port against the old runner, same 1,200 words | same accept/reject decision 94.3%; identical score 69.9%; accepted 29.8% old, 30.3% new |
| speed (`smoke_2026_2_2_speed.sh`), words per minute | 1 process x 12 calls: 555; 1 x 48: 1,910; 4 x 12: 2,165; 4 x 48: 7,387; no retries, no failed calls |
| new recordings (`smoke_2026_2_3_new_recordings.sh`), 1,600 words, 585 recordings, 7 children, 2 shards | 1,600 judged, 0 failed; accepted 38% at 22-26 months (n 118), 55% at 26-30 (239), 73% at 30+ (1,243); 3% of scores between 21 and 79 |
| frame from the production command, 2026.1 part | 1,046,486 words, the same items as `39_frame_2026_2.py` |

- **The same request sent twice agrees on 94% of decisions.** The port check sends the old
  runner's requests again (about three quarters of them word for word; the rest regrouped
  after the capped stop). This is the first estimate of pure repeat agreement; the earlier 89-93%
  figures were across changed set-ups.
- The cost per 1,000 words is $1.83 in every run (291 tokens in, 33 out per word).

**Launch.** `chain_full_2026_2.sh` on ccn2: part 1, the relabelled 2026.1 table (1,046,486
words, cap $2,130); then, once the audio extraction reports 9,038 files and no failures, part 2,
the new recordings (792,578 words, cap $1,613). Four shard processes of 48 calls each, one retry
pass for failed words, then consolidation to parquet. In its first 5 minutes: 10,600 words per
minute, no failed calls, $1.83 per 1,000. `full_pass_progress.py` prints counts.

## Full judge pass over 2026.2: results (`41_full_pass_summary.py`, 2026-12-09)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line: the judge accepts 42% of the 1.84 million child-labelled words in 2026.2 as the
target child saying that word (48% at 18 months and over, 64% at 30 months and over, 19% under
12 months). The largest reason for rejection is not another speaker: in 32% of all words the
judge hears the target child vocalising but not saying the transcribed word. Adults account for
19%, another child for 5%, media for 1%, silence for 0.3%.** These are the judge's decisions,
not human codes; the judge has been checked against a human on 75 clips so far (below).

![Accepted share by age, and why words are rejected](full_pass_by_age.png)

*Figure from `42_full_pass_figure.py`, which reads `full_pass_summary.json` (aggregates only).*

**The run.** 229,896 calls, 14 failed; 1,839,032 of 1,839,064 words judged (32 not, 0.002%);
24,602 recordings, 51 children; $3,368.72 ($1,917.11 for the 2026.1 part, $1,451.61 for the new
recordings; estimate $3,402, caps $3,743). About 10,000 words per minute; 3.5 h end to end,
28 min of it waiting for the audio extraction (9,038 of 9,038 files, no failures). Every check
in `41_full_pass_summary.py` passes: one row per word, parquet and frame hold the same words,
scores in 0-100, decision equals score >= 50.

**Accepted share by age.** Scores are close to all-or-none: 1.9% lie between 21 and 79. The
interval resamples children. "Across children" is the spread of each child's own share (children
with 500 or more judged words in the band).

| Age (months) | Words | Children | Accepted | 95% interval | Across children: min, quartiles, max |
|---|---|---|---|---|---|
| under 12 | 65,505 | 30 | 19.0% | 11-27% | 2, 7, 13, 23, 40 |
| 12-18 | 366,052 | 43 | 23.8% | 19-28% | 5, 9, 16, 27, 45 |
| 18-22 | 346,931 | 39 | 30.1% | 27-33% | 6, 18, 26, 34, 47 |
| 22-26 | 330,321 | 34 | 38.7% | 35-43% | 6, 29, 38, 47, 64 |
| 26-30 | 161,543 | 22 | 51.4% | 44-57% | 15, 35, 45, 54, 66 |
| 30 and over | 568,670 | 16 | 63.6% | 59-67% | 19, 54, 63, 66, 75 |
| all | 1,839,032 | 51 | 42.2% | 35-49% | 6, 20, 34, 43, 65 |
| 18 and over | 1,407,465 | 41 | 48.1% | 40-54% | 6, 28, 37, 48, 65 |

- 776,527 words are accepted, 39% of all 1,971,226 key-child tokens in the two tables (132,194
  of those are outside the frame: not alphabetic, no times, or longer than 3 s).
- The pooled share is above the median child's: children with more words tend to have higher
  shares.
- 2026.1 part 38.1%, new recordings 47.7%. Within an age band the two differ by 3 to 8 points in
  both directions (new higher at 12-18, 18-22 and 30+; lower at 22-26 and 26-30), and the new
  recordings have 4 to 13 children per band. That is the size of the child-to-child spread, so
  there is no sign of a release effect.
- The 18+ figure matches the estimate from the 1,200-word relabel check (48% of kept words).

**Why words are rejected** (% of judged words; one class per word, from the speaker the judge
reports hearing). Numbers 1-3 are the three problems in the mission statement.

| Age | Accepted | 1. adult | 1. media | 2. other child | 3. no speech | 3. target child, not that word |
|---|---|---|---|---|---|---|
| under 12 | 19.0 | 28.7 | 1.8 | 5.4 | 0.4 | 44.7 |
| 12-18 | 23.8 | 25.3 | 1.8 | 7.0 | 0.4 | 41.6 |
| 18-22 | 30.1 | 22.2 | 1.8 | 6.2 | 0.4 | 39.3 |
| 22-26 | 38.7 | 17.6 | 1.6 | 6.1 | 0.3 | 35.7 |
| 26-30 | 51.4 | 15.5 | 0.7 | 3.5 | 0.2 | 28.7 |
| 30 and over | 63.6 | 13.5 | 0.5 | 3.2 | 0.2 | 19.0 |
| all | 42.2 | 19.0 | 1.3 | 5.1 | 0.3 | 32.1 |

- **Not from a child (problem 1): 20%.** Adult women are 271,134 of the rejected words, men
  77,688, media 23,254.
- **Another child (problem 2): 5%.** 94,425 words.
- **The target child, but not that word (problem 3): 32%.** 590,373 words where the judge hears
  the target child; in 571,791 of them it says the word was not said. The human coder saw the
  same thing in batch 4 at 18+ (40% "target child but not that word", 45 clips). True silence
  is rare (5,529 words). So the usual hallucination is a word written over a real child
  vocalisation, and voice-type or speaker-identity methods cannot remove it.
- When the judge hears an adult, another child or media, it says the word *was* said in 82% of
  cases (382,971 of 466,501): those are real words given to the wrong speaker.
- The speaker was "unclear" for 102 words.
- **The other-child share is probably too low.** The judge found only 3 or 4 of 10 clips where
  a coder heard another child (pilot above), and the coder heard one in 14 of 75 batch 4 clips
  (19%) against the judge's 5% here. So some words in "target child, not that word", and some
  accepted words in homes with siblings, are likely another child. The split between problems
  2 and 3 is the judge's, not a measured one.

**Repeatability.** Two earlier runs judged some of the same words in different groups of 8.

| Earlier run | Words | Same decision | Kappa | Identical score | Scores more than 30 apart |
|---|---|---|---|---|---|
| relabel check, 2026.1, 18+ | 800 | 91.6% | 0.81 | 62.5% | 8.8% |
| smoke test, new recordings | 1,600 | 91.7% | 0.81 | 56.2% | 9.0% |

About 8% of decisions flip when the same word is judged again with different neighbours (94%
agreed when the request was the same). The accepted share moves by 1 to 2 points. This bounds
how well any single pass can match a human word by word.

**How this relates to the human codes.** Against a coder the judge at 50 had precision 0.87 and
recall 0.87 at 18+ (45 unfiltered clips, 18 children), and 60% of the words it accepted at
12-18 months were true (30 clips). On those samples the coder found 33% [21%, 48%] of 18+ words
true; the judge's 48% here is token-weighted over the whole release and the batch was not, so
the two are not directly comparable. Emma's full batch 4 codes are the next check, and no human
has coded a word from the new recordings.

**Private outputs on ccn2** (`judge/full_2026_2/`).
- `argon_k8_2026.1.parquet`, `argon_k8_new.parquet`: one row per word (ids, times, word, score,
  decision, heard speaker, word said, model), with `usage_*.json` and the raw jsonl checkpoints.
- `summary.json`: the numbers above.
- `handoff_vocab/tokens_2026.2_judged.csv` (mode 600): every token of both transcript tables,
  12,575,011 rows, one per (video_id, token_id), with speaker, spaCy text, lemma and punctuation
  flag, part, and the judge's score, heard speaker and word-said for the 1,839,032 judged words.
  Speaker values are FEM, KCHI, MAL, OCH, unknown. For the vocabulary estimator.
- `handoff_vocab/kchi_by_child_month.csv` (mode 600): 755 child-by-month rows: words in frame,
  judged, accepted, and rejected words by heard speaker.

**Not done.**
- No second pass, so reliability rests on the 2,400 repeated words above.
- Under 18 months the judge's accepted words were 60% true on 30 clips; treat those bands as
  unvalidated.
- The 74 GB working audio copy is still on `/data2`.

**Landed in the release tree (`43_land_child_speech_2026_2.py`, 2026-12-09).** With write access
from the tree's owner, the layer is in `/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/`:
- `child_speech_2026.2.parquet` (1,839,064 rows, both parts, a `part` column, keys first),
  `usage_child_speech_2026.2.json`, a README (source: `bv-annotations/child_speech/README_release_2026.2.md`),
  and `raw/` with the 8 per-word checkpoints, 8 per-call logs, the two frames and their counts,
  per-part usage, and `source_transcripts.json`. 26 files, 338 MB, all real files (no links).
- 26 rows added to `outputs/MANIFEST.tsv`; every `outputs/` row matches its file's size and md5.
  One bullet added to the tree's `outputs/README.md` and its manifest row refreshed.
- The landed parquet reads back with the same counts (1,839,032 judged, 776,527 accepted, no
  duplicate keys, every recording in the release index).
- 2026.2 has no transcript layer in the tree yet. The layer's README names the two working
  tables it joins to and their md5s. The relabelled 2026.1 table has exactly the released 2026.1
  table's 8,301,063 `(video_id, token_id)` keys and tokens; 2.9% of speaker labels differ.
- Not landed: the vocabulary hand-off tables (private to that project) and the summary by child.
- The release index has 51 subject ids; the tree's README says 50 children.


## Batch 4 scored: the judge against the first coder (`44_batch4_score.py`, `45_batch4_figure.py`, 2026-12-10)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** At 18 months and over the released layer works: 87% of the words it accepts
are words the coder heard the target child say, against 47% of all child-labelled words, and it
keeps 80% of the true ones (F1 83% against 64% for trusting every word). Three limits: the
transcript and its speaker labels already miss about 30% of what the child says, so only about
half of the child's words end up accepted; precision is lower in homes with siblings (79%
against 93%); and at 12-18 months the two coders do not agree on which accepted words are real,
so that age is still unvalidated.

![Batch 4: the judge against a human coder](batch4_validation.png)

**What was coded.** Emma (coder 1) coded all 377 clips and 40 windows, blind to age and to the
judge. Only categorical columns and the window word numbers were read. Truth is "target-child
word" as before (target child speaking, a word, and the transcript's word matches or partly
matches), strict unless marked. Four cells held "UNSURE", which is not in the code list; they
count as unclear. The batch covers the 23 children with CDIs, 2026.1 recordings, words of 3 s
or less. Intervals resample children. "Weighted" turns the even-over-children draw back into
all words (each child's word count over clips drawn).

**The four checks stated in `AUDIT.md`.**

| Check | Result |
|---|---|
| 1. Judge beats trusting every word (18+, pooled) | **Yes.** F1 85% against 64%, gain +21 points [+12, +30], for the run made when the batch was drawn. Released layer: 83% against 64%, +19 [+10, +28]. |
| 2. At 22+ months some cut keeps half the words at 90% right (placeholder bar) | **Borderline.** At the cut of 50 the layer keeps 46% of clips at 90% right; weighted to all words it keeps 54% at 91% [78%, 98%]. Only 52% of clips are true, so "half" needs near-perfect recall. |
| 3. Coders agree, kappa at least 0.6 | **Yes at 18+, no at 12-18.** All 75 double-coded clips: 0.65 [0.47, 0.81]. 18+ (45 clips): 0.86 [0.69, 1.00]. 12-18 months, accepted words (30 clips): 0.29 [-0.09, 0.62]. |
| 4. Under 18 months, a child is usable with 3 of 7 accepted clips real | 13 of 16 children with 7 clips pass, 3 fail; 6 children have too few clips. See the cautions below before using this. |

**18 months and over: how many child-labelled words are right** (240 random words, 22 children).

| Age (months) | Clips | Children | Target-child word | Weighted to all words |
|---|---|---|---|---|
| 18-22 | 60 | 22 | 33% [20%, 48%] | 35% [20%, 49%] |
| 22-26 | 60 | 15 | 43% [30%, 55%] | 41% [31%, 53%] |
| 26-30 | 60 | 14 | 55% [40%, 69%] | 67% [42%, 87%] |
| 30 and over | 60 | 12 | 57% [42%, 72%] | 62% [40%, 81%] |
| all 18+ | 240 | 22 | 47% [36%, 57%] | 53% [38%, 64%] |

- The rest (unweighted): target child but not that word 35%, adult 7%, another child 5%, a child
  but unsure which 3%, media or unclear 2%. The target child is speaking in 82% of clips. So
  the main error is a word written over the child's babble or another word, as the judge's own
  labels said in the full pass.
- Children differ a lot: for the 13 children with 8 or more clips the share runs 8%, 35%, 59%,
  69%, 76% (min, quartiles, max).
- The judge accepts 44% of these clips and the coder finds 47% true, so the judge's accepted
  share is close to the true share in aggregate.

**18 months and over: the released layer as judge** (the 229 clips still labelled as the child
after the speaker-label fix; accept at 50).

| Age (months) | Clips | Precision | Recall | F1 | F1, trusting every word |
|---|---|---|---|---|---|
| 18-22 | 56 | 76% [56%, 94%] | 89% [75%, 100%] | 82% [67%, 93%] | 49% |
| 22-26 | 59 | 95% [86%, 100%] | 81% [65%, 93%] | 88% [77%, 95%] | 61% |
| 26-30 | 57 | 88% [71%, 100%] | 70% [48%, 87%] | 78% [59%, 90%] | 73% |
| 30 and over | 57 | 87% [73%, 97%] | 84% [72%, 94%] | 86% [76%, 92%] | 72% |
| all 18+ | 229 | 87% [79%, 93%] | 80% [72%, 87%] | 83% [77%, 89%] | 64% |
| all 18+, weighted | 229 | 90% [77%, 96%] | 85% [76%, 93%] | 87% [77%, 93%] | 70% |

- The gain is clear up to 26 months and at 30+; at 26-30 it is +5 points [-13, +20].
- The run made at the draw (1 word per call, all 240 clips) gives precision 89%, recall 81%, F1
  85%. It and the layer make the same decision on 90% of clips (kappa 0.80). AUC 0.92 and 0.90;
  the ASR word score alone 0.64.
- Raising the cut buys little: at 90 the layer is 93% right and keeps 69% of true words (22+);
  at 95, 94% and 56%.
- The speaker-label fix by itself changes nothing here: 11 clips lost the child label and 4 of
  them were true.
- **False accepts (13 of 100 accepted):** 7 are the target child saying something else, 3 another
  child, 3 a child the coder could not place.
- **False rejects (22 of 109 true words):** three quarters scored 10 or less. In 16 the judge heard the
  target child but not the word; in 6 it heard a woman.
- **Siblings.** In homes the detector calls multi-child (112 clips) 41% of words are true and the
  layer's precision is 79%, recall 76%. In single-child homes (128 clips) 52%, 93% and 83%. Of
  13 clips where the coder heard another child speaking, the judge calls 7 the target child.
- **Whose codes.** On the 42 double-coded clips the layer's F1 is 82% against coder 1 and 90%
  against coder 2. The coders differ from each other about as much as the judge differs from
  either (coder 2 scored against coder 1: F1 82% on all 75).

**12-18 months: words the judge accepted** (137 clips, 22 children).

- 55% [43%, 66%] are target-child words (66% if "a child, unsure which" counts). The rest:
  another child 15%, target child but not that word 15%, unsure which child 13%.
- Single-child homes (57 clips, 10 children): 77% true. Multi-child homes (80 clips, 12
  children): 39%, with another child in 26% and an unplaced child in 20%.
- Per child, true of coded: 7/7, 6/7, 6/7, 5/7, 5/7, 4/7 (five children), 3/7 (three), 2/7, 1/7,
  0/7; and for children with fewer clips 5/6, 5/5, 2/5, 0/5, 2/3, 0/1.
- The judge's score does not sort these further (AUC 0.60). The released layer now accepts 100
  of the 126 still labelled as the child; 58% of those are true, and 50% of the 26 it rejects.
- Scaled up, about 8% of child-labelled words at 12-18 months would be true accepted words, and
  three children hold half of them.
- **Cautions.** The coders agree on only 67% of these clips (kappa 0.29, 30 clips), mostly over
  who is speaking and word against babble. Rejected words were not coded at this age, so there
  is no recall. Treat 12-18 months as unvalidated.

**How many of the child's words survive** (40 ten-second windows at 18+, 16 children; the coder
heard target-child words in 20 of them, 80 words in all).

| Step | Words | Share of the 80 | Weighted to all windows |
|---|---|---|---|
| in the transcript | 65 | 81% [64%, 94%] | 79% [59%, 95%] |
| and labelled as the child | 56 | 70% [50%, 85%] | 69% [46%, 86%] |
| and accepted by the layer | 41 | 51% [28%, 69%] | 47% [24%, 66%] |

- The 9 transcribed words with another label: 6 given to a woman, 3 to "unknown". The label
  fix changes none of them.
- By age band, heard and accepted: 10 and 1 (18-22), 18 and 14, 26 and 15, 26 and 11 (30+).
- In the windows 72% of the 78 child-labelled words were ticked as the child's, and 95% [89%,
  100%] of the 43 the layer accepts. That 72% is higher than the 47-53% from the clips. My
  reading: in the windows the coder sees the word list and ticks words in one step, with no
  separate "word or babble" code, and windows with a lot of child speech dominate. The clips
  are the designed estimate of precision.
- Two coders on the 8 double-coded windows: kappa 0.70 over 128 listed words (6 and 8 ticked).
- Rough arithmetic across the two samples, not a measured figure: with precision 87% and
  end-to-end recall 51% the layer's F1 for "words the child said" is about 64%; trusting every
  child label (precision about 50%, recall 70%) gives about 58%. The judge mainly buys
  precision.

**Not covered.** No clip from the new 2026.2 recordings, from the 28 children without CDIs,
from under 12 months, or from words longer than 3 s. One coder for most clips. The window
estimates rest on 80 words.

**Private files on ccn2.** `listening/coded_batch4_EM.csv`, `coded_batch4_windows_EM.csv` (mode
600), `listening/batch4_score.log`, `listening/batch4_score.json` (aggregates; copied here as
`batch4_score.json`).

**Layer README updated (2026-12-10).** The validation numbers above are now in the layer's
README in the release tree (`/ccn2b/dataset/babyview/2026.2/outputs/annotations/child_speech/README.md`;
its `MANIFEST.tsv` row refreshed, all 32 rows match their files) and in
`babyview-project/bv-annotations` pull request 3 (docs only, open). The earlier tree README and
manifest are kept on ccn2 in `judge/full_2026_2/land/`.

## Verb counts available from the judged layer (`46_verb_counts_check.py`, 2026-12-10)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

Asked by the verb-analysis session; full answer in `docs/HANDOFF_verbs_v2_reply.md`. No export
has been made. For the 24 children in the key at 18 months and over: 113,706 accepted verb
tokens (96,834 at a cut of 90), 55% of them from recordings new in 2026.2; 22 of 73 Words &
Sentences administrations (11 children) have 1,000 or more within two months either side. Of
4,542 child-by-lemma verb types, 34% rest on a single accepted token. On the coded clips the
layer's precision shows no trend with word frequency or with how often the child uses the
word, but only 5 accepted clips come from single-token types.

## Verb export v2 from the judged layer (`47_verb_export_v2.py`, 2026-12-10)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** The second verb export is made (aggregates only, same pseudonyms as the
first). It is on ccn2 in `export_v2/` and committed here in `data/babyview/v2/` (Mike approved
committing the aggregate files on 2026-12-10; the folder is git-ignored, so they were added by
name). Judging cuts the verb "leak" at 12 months and under from 41 to 8
tokens per hour, not to zero.

- **Size.** 24 children, 521 child-months, 20,332 recordings, 3,247 hours (lower bound).
  1,683,293 child-labelled tokens, 93.5% judged, 706,516 accepted. Whitelisted verb tokens:
  314,920 labelled, 128,993 accepted at 50, 109,119 at 90 (63,290 and 65,703 accepted in the
  2026.1 and new recordings).
- **Against the first export**, same recordings and 23 children: 915,429 child tokens against
  902,201 (the corrected labels add 1.5%); whitelisted verb tokens 168,389 against 168,273.
- **Leak floor, 12 months and under** (22 children with an hour or more, 411 hours): 7.7
  accepted verb tokens per hour pooled, against 41.2 labelled. By child: 0.0, 0.5, 6.8, 14.0,
  31.3 (min, quartiles, max). A quarter of the children are near zero; the top quarter still
  have 14 or more an hour.
- **Paired administrations.** Of 73 Words & Sentences administrations (22 children), 31 have 500
  or more accepted verb tokens within two months either side, 22 have 1,000 or more (11
  children), 9 have 2,000 or more.
- **Rejected verb tokens by who the judge heard:** target child 90,954, adult 58,953, another
  child 17,289, media 3,823, none or unclear 898.
- **Age.** Recording date minus rounded date of birth, as in the first export. The birth-date
  file and the registry agree for all 23 children in both; one child (`bv13`) is only in the
  registry and so is new in this export. 15 of 20,347 recordings have no usable date (8,752
  tokens dropped).
- **Checks before it left ccn2.** Every lemma is on the whitelist, every form is a listed verb
  form, every id is a pseudonym, all other fields are numbers, and no file contains a subject
  or recording id.
- **Not done.** No export for the 27 children outside the key (they have no pseudonyms and no
  CDIs). The proposed listening batch on accepted verb tokens has not been drawn.

## Second child in the recording: a first look at pooled signals (`48_second_child_signal.py`, 2026-12-10)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line: pooling the existing signals over a recording does detect a second child, but
mostly by re-finding which homes have one. Inside sibling homes it is too weak, and the sibling
is in too many recordings, for a recording-level filter to fix the 12-18 month problem.**

**What the new transcript table has.** The 2026.2 table added to the release tree on 2026-12-10
(12.65M words, 25,250 recordings) has, per word, a voice type (key child 16%, other child 6%,
woman 51%, man 14%, unknown 14%) and a diarization speaker id. The speaker ids are cluster
labels within a recording (23 distinct labels in the whole table; 5% of words have none); they
do not say who a cluster is across recordings. The two do not line up well: 76% of words carry
their cluster's majority voice type, and 34% of recordings have two or more clusters that are
mostly key child. All 1.84M words of the judged layer join to this table by recording and token
id.

**Signals tested**, each for the whole recording, for the minute each side of a word, and for
the word's speaker cluster (always leaving the word itself out): other-child share of
child-voiced words; how child-voiced words split across clusters; the judge's "heard another
child" share and reject rate; share of child-labelled words in utterances of four or more
words. A composite is the mean rank of five of them, chosen beforehand. Truth is the first
coder's batch 4 codes (377 clips, 350 recordings, 23 children, 12 in multi-child homes).

| question (AUC, 0.5 = chance) | other-child share, recording | judge heard another child, cluster | cluster split | composite |
|---|---|---|---|---|
| coder heard another child in the clip, yes (17 of 377) | 0.86 | 0.79 | 0.64 | 0.86 |
| same, yes or unsure (33 of 377) | 0.75 | 0.69 | 0.66 | 0.78 |
| same, multi-child homes only (28 of 192) | 0.67 | 0.65 | 0.65 | 0.73 |
| accepted word at 12-18 months is wrong (42 of 100) | 0.72 | 0.75 | 0.62 | 0.75 |
| same, multi-child homes only (36 of 63) | 0.68 | 0.71 | 0.58 | 0.69 |
| accepted word at 18+ months is wrong (13 of 100) | 0.71 | 0.62 | 0.66 | 0.69 |

- **Most of the signal is the home.** For accepted words at 12-18 months, knowing only whether
  the home is multi-child gives AUC 0.70. Single-child homes: 31 of 37 accepted words are true
  (84%); multi-child homes: 27 of 63 (43%).
- **Inside multi-child homes the cleanest third is still poor.** By third of the composite,
  12-18 months: 13 of 21 true (62%), 8 of 21 (38%), 6 of 21 (29%). At 18+ months: 13 of 14,
  11 of 14, 10 of 15.
- **A recording rule keeps little.** At 12-18 months in multi-child homes the median accepted
  word is in a recording where 29% of child-voiced words are labelled other child; 19% of
  accepted words are in recordings at 10% or less and 37% at 20% or less (246 accepted words
  from the random pool, 12 children). In single-child homes 91% are at 10% or less.
- **As a rule over all homes** ("other-child share of the recording at most 10%"): keeps 46 of
  100 accepted clips at 12-18 months, 78% true, against 41% of those dropped. 32 of the 46 are
  from single-child homes.
- **Diarization clusters add little** as they stand: pooling the judge within a cluster is no
  better than pooling it over the recording, and the cluster split is the weakest signal.
- **The minute around the word is no better than the whole recording.**

**Limits.** One coder; the two coders agreed poorly at 12-18 months (kappa 0.29), which caps
any AUC against these codes. The 12-18 clips are judge-accepted words, at most 7 per child, so
thirds rest on 21 clips and are not child-weighted. The home split itself comes from the
other-child share per child, so "home" and the recording share are not independent. No
recordings new in 2026.2 are in the coded set.

## Loudness pilot: is the wearer louder than a sibling? (`49_loudness_pilot.py`, 2026-12-10)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line: yes, by about 8 dB, and level tells the target child from another child about
as well as the pooled transcript signals do (AUC 0.76). It is a real and independent cue, but
on its own, or added to the recording signal, it does not make sibling homes usable at 12-18
months by filtering.**

**What was measured.** For all 726 word clips the first coder has coded (batches 1, 2 and 4;
509 recordings, 23 children), the word's level in the source recording, against that
recording's own noise floor, adult-labelled words and child-labelled words. "Peak" is the
loudest 60 ms within 0.1 s of the word, so that timing error in the transcript matters less.
No model, no listening, no spend.

| who the coder heard | clips | peak above noise floor (median, dB) | peak above the recording's adult words (dB) | share of the recording's words that are quieter |
|---|---|---|---|---|
| target child | 553 | 35.8 | +5.4 | 76% |
| a child, unsure which | 25 | 32.1 | +3.7 | 66% |
| other child | 81 | 27.4 | -0.5 | 43% |
| adult | 55 | 34.3 | +3.0 | 66% |

- **Target child against another child:** AUC 0.76 [0.70, 0.81] for peak above the noise floor
  (553 against 81 clips); 0.76 in multi-child homes alone, 0.77 under 18 months, 0.71 at 18
  months and over. It holds within children: 0.61 to 0.80 in each of the nine children with
  three or more clips of each kind.
- **It does not separate the target child from adults** (AUC 0.53). Adults are loud and often
  close; the judge already handles them.
- **Without any human code** the same pattern shows: key-child-labelled words sit a median
  6.3 dB above adult words in single-child homes and 4.5 dB in multi-child homes, as expected
  if some of the "key child" words in those homes come from further away.

**Words the judge accepts at 12-18 months (batch 4, 100 clips).**

| | all homes (100, 58% true) | multi-child homes (63, 43% true) |
|---|---|---|
| AUC for "not the target child", level above adult words | 0.81 | 0.79 |
| AUC for "wrong", level above adult words | 0.71 | 0.70 |
| AUC for "wrong", recording's other-child share (previous section) | 0.72 | 0.68 |
| AUC for "wrong", both (mean rank with level above the noise floor) | 0.74 | 0.73 |
| true in the quietest, middle and loudest third | 33%, 64%, 76% | 24%, 48%, 57% (by level above the noise floor) |

- **Why "wrong" is harder than "not the target child":** of the 42 wrong accepted words, 14
  are another child, 15 a child the coder could not place, and 12 the target child saying
  something else, which loudness cannot catch.
- **The loudest third in multi-child homes is still about half wrong** (12 of 21 true), against
  84% true in single-child homes with no filter. The base rate in these homes is too poor for
  a cue of this strength to rescue.
- **At 18 months and over there is little to gain:** 13 wrong among 100 accepted, 6 of them
  another or unplaced child.

**Limits.** A crude level measure: no correction for the camera's gain control, for overlap
with adult speech, or for how loud different kinds of sound are (vocalisations are about 5 dB
quieter than words). One coder; coders agree poorly at 12-18 months. The other-child clips are
concentrated (24 of 81 from one child). Thirds rest on 21 to 34 clips.

## Batch 5 drawn: rarely accepted words, for the vocab-correct project (`50_handcheck_batch.py`, 2026-12-11)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** 661 clips are drawn and were uploaded to the Stanford Drive folder on
2026-12-11 (30 FLAC zips, 115 MB, checksums matched before upload). Coding finished on
2026-12-17; results are in "Batch 5 scored" below.

**Why.** The vocab-correct project's estimate of total vocabulary turns on words with only one
or two judge-accepted tokens. It asked (Mike approved, 2026-12-11) whether the target child
really said them, for six children in single-child homes: the three lowest- and three
highest-scoring at their last CDI. Its sample is 578 child x month x lemma rows, 661 accepted
tokens: 378 of words not on the CDI form, 163 of checklist words the parent ticked, 120 of
checklist words the parent did not tick. Existing codes cannot answer this: 25 accepted clips
of rarely used words, 21 true.

**How the tokens were found.** The vocab-correct token table has no recording or token ids. The
script rebuilds its row filter on the hand-off table it was made from (11,616,033 rows; speaker,
word, lemma and score equal row by row), then re-runs the vocab-correct export rule with ids
kept. Every sample row has exactly its stated number of accepted tokens (578 of 578 rows, 661
tokens). Times come from the released child_speech layer.

| | |
|---|---|
| clips | 661, from 487 recordings; 391 in 2026.1 recordings and 270 in recordings new in 2026.2 |
| child's age at the token | 12 to 32 months, median 24; 61 clips under 18 months |
| judge score 90 or more | 77% |
| two-word tokens ("ice cream" kind) | 2 |
| double-coded | 100 (61 off-form, 19 ticked, 20 unticked) |
| audio | 117 minutes; each clip is the word with 5 s each side |

**Coding.** As batch 4's clips (speaker, speech type, word match), without "another child in
the clip" and with one new column, `repeats_adult`: for words the target child said, whether an
adult says the same word in the few seconds before. Rows are in random order and the sheet has
no group columns, so coders are blind to score group and word group; they do see the
transcript's word, as in every batch. Sheets on Drive: `coding_sheet_batch5` (all rows) and
`coding_sheet_batch5_second` (the 100 double-coded rows). Instructions are in `CODING.md` and
the Drive instructions document.

**What goes back to vocab-correct** (aggregates only): verdict counts (target child said the
word; target child said something else; another speaker; unclear) by score group x word group x
one or two tokens, lemmas with at least one confirmed token, and margins by age band (12-17,
18-23, 24-29, 30+ months; 61, 247, 292 and 61 clips) x word group and x score group. The
private key on ccn2 (`listening/batch5/key.csv`) keeps each clip's sample row, so other cuts
need no recoding.

**Limits.** These are the first coded clips from recordings new in 2026.2. Under 18 months the
two coders agreed poorly in batch 4, and only 61 clips fall there. The sample is six children
in single-child homes and says nothing about homes with siblings.

## Per-recording word counts for the input paper (`51_recording_export.py`, 2026-12-15)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** One row per recording for the 34 children with a CDI: 22,748 recordings,
3,639 hours, 1,697 adult-labelled words per hour of video. The file is on ccn2
(`rec_export/recordings.csv`, private). It is not in this repository and must not be.

**Why.** The input paper (standard_model_2) measures input as adult words per hour of video
and is being rebuilt on 2026.2. It asked for counts by voice-type label per recording, with
the judge's verdict on child-labelled words, under its own rule: alphabetic words with ASR
score 0.3 or more.

**Columns.** `child_id` (vocab-correct's pseudonyms), `rec` (random running number within
child), `age_months`, `minutes`, `percent_english`, `part`, `date_inferred`, `has_transcript`,
`n_fem`, `n_mal`, `n_och`, `n_unknown`, `n_kchi`, `n_kchi_accepted` (judge score 50 or more),
`n_kchi_adult` (score under 50, judge heard a woman or man), `n_kchi_unjudged`. No recording
ids, dates, start times, file names or subject numbers.

**How it was built.**
- Recordings: every row of the 2026.2 release index for these children. Duration, date, birth
  date, percent English and release membership come from the registry snapshot shipped with
  the release.
- Words: the release transcript table, with the judge's score and heard speaker joined from
  the hand-off table by recording and token. Labels agree on every shared row.
- Age: registry recording date minus registry birth date, in months of 30.4375 days. For the
  30 children with a birth date in `demogs.csv` it equals the age vocab-correct used. For the
  other 4 the registry has a birth date; vocab-correct had estimated one, and the registry age
  differs from that estimate by -2, 2, 3 and 17 days.

| | |
|---|---|
| recordings | 22,748 (13,806 in 2026.1, 8,942 new); 25 to 2,490 per child, median 412 |
| with a transcript | 22,701 |
| hours of video | 3,639; 3,462 for the 32 children at 80% English or more |
| age | 5.7 to 52.4 months, median 19.8 |
| words counted, of all transcript rows | 77%: woman 83%, man 75%, key child 70%, other child 66%, unknown 69% |
| adult-labelled words | 4,989,946 woman + 1,183,490 man |
| child-labelled words | 1,280,081: 46% accepted, 16% heard as an adult (210,106), 9% unjudged |
| other-child and unknown | 423,403 and 1,137,742 |

**Things a user of the file should know.**
- The ASR score rule drops child words more often than adult words (70% kept against 83%).
- Moving the child-labelled words the judge heard as an adult would add 3.4% to adult words.
- 210 recordings have a transcript in the release table but were never judged: they were not
  in the hand-off table. Their child-labelled words are all unjudged. In all, 351 recordings
  have child-labelled words and no judged one.
- 47 recordings have no transcript; their counts are zero and `has_transcript` is 0.
- The registry date is marked as inferred for 4,069 recordings (18%, all 34 children).
- For 4 recordings the registry date and the date in the recording id differ by a year; the
  registry date is used. One recording has no registry date or duration; both are left blank.

**Adult-labelled words that were really the target child's.** There is little evidence, and
none under 18 months. In the 40 coded ten-second windows of batch 4 (18 months and over), 344
listed words carry an adult label; the coder ticked 6 as the target child's (1.7%; 0.9%
weighted to all windows). All 6 carry the woman label and sit in 4 windows. With the ASR score
rule it is 3 of 299 (1.0%; 0.5% weighted). By age band (adult-labelled, ticked): 105 and 0
(18-22 months), 69 and 1, 93 and 5, 77 and 0 (30+), so the windows cannot show an age trend.
In batch 1, none of the 20 woman-labelled control clips was coded as the target child. The
judge accepted 1 to 2% of 300 adult-labelled control words in the pilot. No listening batch
has sampled adult-labelled words under 18 months.

## Batch 5 scored: rarely accepted words (`52_handcheck_score.py`, 2026-12-17)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

**Bottom line.** Of 661 judge-accepted tokens of words a child was credited with only once or
twice, the target child said the word in 494 (75%; 95% interval 71% to 78%). Who is speaking
is almost never the problem: the target child is the speaker in 638 clips (97%). The word is
the problem: in 124 clips (19%) the child said a different word or was babbling. Two coders
agreed on 80% of clips (kappa 0.47), so a single clip's verdict is noisy; the totals are
steadier.

**Verdicts** (main sheet; one coder per clip):

| verdict | clips | |
|---|---|---|
| a. target child said the word | 494 | exact 402, in a child's pronunciation 92 |
| b. target child, something else | 124 | not a word 70, another word 54 |
| c. another speaker | 16 | adult 14, another child 2 |
| d. unclear | 27 | word match unclear 20, media 7 |

When the target child said a word at all, it was the transcript's word in 494 of 548 clips
(90%).

| share of clips with verdict a | | |
|---|---|---|
| word group | not on the CDI form 75% (282 of 378) | on the form, parent ticked 82% (133 of 163); parent did not tick 66% (79 of 120) |
| child's score group | high 83% (257 of 311) | low 68% (237 of 350) |
| lemma has one or two tokens | one 71% (251 of 353) | two 79% (243 of 308) |
| age in months | 12-17: 54% (33 of 61); 18-23: 73% (181 of 247) | 24-29: 77% (226 of 292); 30+: 89% (54 of 61) |
| judge score | 50-79: 43% (13 of 30); 80-89: 66% (82 of 125) | 90+: 79% (399 of 506) |
| recording | in 2026.1: 76% (296 of 391) | new in 2026.2: 73% (198 of 270) |

By child the share runs from 57% to 93% (six children, 92 to 118 clips each): 74%, 80% and
93% in the high group, 57%, 68% and 78% in the low group.

**Lemmas.** The 661 tokens are 507 child x lemma units. At least one token is confirmed in 393
(78%; 95% interval 74% to 81%): 77% of words not on the form (230 of 300), 82% of ticked words
(97 of 118), 74% of unticked words (66 of 89). With one token, 251 of 353 units are confirmed
(71%); with two tokens, 142 of 154 have at least one confirmed (92%) and 101 have both (66%).

**Repeating an adult.** In 115 of the 494 confirmed clips (23%) an adult says the same word in
the few seconds before the child: 27% for words not on the form, 20% for ticked words, 18% for
unticked words.

**Two coders.** Alyssa coded 575 clips of the main sheet and Emma 86; Emma coded all 100 clips
of the second sheet. So 89 clips have two different coders, and 11 were coded twice by Emma.

| | different coders (n 89) | same coder twice (n 11) |
|---|---|---|
| verdict a or not: agreement | 80%, kappa 0.47 [0.26, 0.67] | 91%, kappa 0.81 |
| four verdicts: agreement | 76%, kappa 0.43 [0.23, 0.62] | 91%, kappa 0.83 |
| target child speaking: agreement | 97% | 100% |
| verdict a: main sheet, second sheet, both, either | 64, 68, 57, 75 | 7, 6, 6, 7 |

Of the 18 clips where two coders disagree on a, 14 are word against babble or another word.
The share with verdict a is 72% from one coder and 76% from the other, 64% if both must say
so and 84% if either does. Kappa is lower than on batches 1 and 2 (0.84) partly because most
clips here are a, which leaves little room above chance agreement. The coders also use
"partial" differently: of 57 clips both call a, they agree on exact against partial in 40.

**Cleaning.** Three cells were outside the allowed codes: a speaker typo that names an adult
either way (counted as an adult), a word typed into `word_match` (counted as unclear), and "NO"
for "NO_MATCH". Three clips coded babble or vocalisation with a matching word count as b,
because speech type is coded before the coder reads the word.

**Limits.** Six children in single-child homes; nothing here speaks to homes with siblings.
The tokens are the rare ones by design, so these shares do not describe accepted child words in
general. Coders see the transcript's word when they judge the match, which can pull them toward
"match". Only 61 clips are under 18 months. The private file `listening/batch5/verdicts.csv`
on ccn2 holds the verdict for each clip beside its sample row.
