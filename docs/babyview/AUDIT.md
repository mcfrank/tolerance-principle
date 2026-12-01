# Audit of all child-labelled speech: sampling design (draft)

*Drafted with Claude Fable 5.2; not yet reviewed by a human. This is a proposal: nothing has
been sampled or coded. The checks are stated before any data are collected.*

## Bottom line

Two human-coded samples would tell us how far the child-labelled speech in the BabyView
2026.1 transcripts can be trusted, for all words and not only verbs:

- **Arm P, 560 short clips of single words:** how often a word labelled as the child was
  really said by the target child, and which kind of error it is when it was not.
- **Arm R, 200 ten-second windows:** how many of the target child's words the transcript
  misses, and whether they were dropped or given to another speaker.

Together that is about 10 hours of coding for one coder, plus 2.5 hours for a second coder
on a quarter of the items. A calibration model fitted to the codes then gives every
child-labelled word a probability of being right.

## What is being estimated

The population is the 897,435 alphabetic words that the transcript labels as the key child,
for the 23 children with CDIs (12,374 recordings). Counts are from `25_audit_frame.py`.

| Quantity | Definition |
|---|---|
| **Precision** | Of words labelled as the child, the share the target child said. |
| **Error 1: not a child** | Speaker coded adult, media or nothing. |
| **Error 2: another child** | Speaker coded as another child. |
| **Error 3: wrong content** | Target child, but babble or a different word. |
| **Recall** | Of words the target child said, the share transcribed and labelled as the child. |

Both are reported by age band and home type (single-child or multi-child). The main figure
is averaged over children, because the analyses that use it are per child. A figure weighted
by words is secondary. Intervals come from resampling children.

Word error rate is not used. It mixes the three errors, ignores the speaker, and exceeds 1
when the ASR writes words over babble.

## Arm P: precision, by single word

**Frame.** All 897,435 words, less the 5.7% longer than 3 s. Those long tokens are left out
of the audit, so analyses should drop them too.

**Strata.** Six age bands by two home types:

| Age (months) | Single-child: words (children) | Multi-child: words (children) | Clips per cell |
|---|---|---|---|
| under 12 | 23,642 (8) | 29,710 (9) | 30 |
| 12–18 | 78,178 (10) | 176,068 (12) | 50 |
| 18–22 | 53,221 (10) | 75,705 (12) | 50 |
| 22–26 | 73,616 (8) | 47,245 (7) | 50 |
| 26–30 | 92,049 (8) | 24,799 (6) | 50 |
| 30+ | 203,370 (7) | 19,832 (5) | 50 |

Within each cell the draw is split two more ways, and weights undo both splits:

- **Speaker classifier rerun:** words where the rerun hears only the key child, against all
  others. Single-child homes take 40 and 10 clips; multi-child homes take 30 and 20. The
  rerun hears another child at 17–37% of words in multi-child homes and under 2% in
  single-child homes.
- **Word frequency:** 30% of clips from the 50 most frequent word types and 70% from the
  rest. The top 50 types are 51% of all words, so an even draw would spend half the coding
  on them.

Clips are spread over children in proportion to the square root of each child's word count,
with at least three per child. Words already in batches 1 to 3 are left out.

**Coding.** The batch 1 columns `speaker`, `speech_type` and `word_match`, with the batch 3
speaker codes. Clips carry 5 s of context on each side, as in batch 3, so that voices can be
compared. A quarter of rows are double-coded.

**Expected precision of the estimates.** With 50 clips, a cell's interval is about ±0.14
before allowing for the few children per cell. Pooling the four bands from 18 months gives
about ±0.07 per home type. The real limit is 5 to 12 children per cell.

## Arm R: recall, by ten-second window

Single-word clips cannot measure recall, because most missed words are spread thinly through
5.9 million words with other labels. A window coded in full avoids that.

**Frame.** Ten-second windows from recordings at 18 months and older. Younger children say
too few words for recall to be estimated.

**Strata.** Four age bands by two home types, 25 windows per cell. In each cell, 20 windows
contain key-child speech according to the rerun and 5 do not.

**Coding.** The sheet lists the ASR's words in the window, numbered, without speaker labels.
The coder gives:

- `chi_words`: the numbers of the listed words the target child said.
- `chi_missing`: how many more words the target child said that are not listed.
- `other_child_in_clip`: yes, no or unsure.

That separates words the ASR dropped from words it gave to another speaker. It also gives a
second precision estimate.

**This protocol is new.** Counting a talkative child's words is harder than judging one
word. A trial of 30 windows, all double-coded, should come first.

**What the frame count already shows.**

- 16% of the rerun's key-child speech (53.8 of 331.1 hours) has no ASR token at all. The
  median such segment lasts 0.9 s.
- 613,599 words carry another label although the rerun hears the key child at that moment.
  In 93% of those, the rerun also hears an adult or another child there.

## Calibration model

A logistic regression of "target child said this word" on measures that exist for every
word:

- age and home type;
- the rerun's verdict at the word (key child, other child, adult, nothing);
- the ASR's word score;
- word duration, word frequency, and whether it is a CDI word.

Two more measures are computed for the sampled words first and extended only if they help:

- **BabAR acoustic support.** It exists for 106 recordings; the rest is a CPU job.
- **Gemini 4 Argon's codes.** This needs Mike's approval, because the Vertex approval
  covered only the first 349 clips.

In batch 1 at 26+ months the ASR score alone separated real child words with an AUC of 0.65,
and BabAR support with 0.71. Both were near chance under 14 months. Batch 1 was drawn in
designed strata, so these are rough guides.

**Checks, stated in advance.**

1. **Held-out accuracy:** leave one child out, then report AUC and predicted against
   observed precision in fifths of the prediction.
2. **Precision against yield:** the precision reached when keeping the top 90%, 75% and 50%
   of words.
3. **Usable or not:** the model is worth applying if, from 22 months, some cut keeps at
   least half the words at 0.90 precision or better. Mike should set this bar; it is a
   placeholder.

Batches 1 to 3 can train the model. Only the audit sample tests it.

## What the audit will not give

- **Error rates per word type.** About 600 clips cannot cover 14,370 types. For vocabulary,
  per-word false rates come from the under-12-month recordings in single-child homes, where
  the true count is near zero. Arm P's under-12 cells test that assumption.
- **Other children.** VTC 2.0 scores exist only for these 23 children.
- **Recall under 18 months.**

## Order of work

1. Trial of 30 windows for arm R, double-coded.
2. Half of each arm (280 clips, 100 windows), then first estimates.
3. The second half, sized by what the first half shows.

## Choices for Mike

- The bar in check 3.
- Whether to drop words longer than 3 s from all analyses.
- Whether the main estimate is per child or per word.
- Whether Argon may code the audit clips.
