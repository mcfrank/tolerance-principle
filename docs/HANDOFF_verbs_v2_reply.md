# Reply to `HANDOFF_verbs_v2.md`: facts from the session that holds the judged tokens

*Drafted with Claude Fable 5.2; not yet reviewed by a human. 2026-12-10. Facts only; Mike
decides whether the export or the listening batch is run. Numbers are aggregates from
`docs/babyview/46_verb_counts_check.py` (log on ccn2, `listening/verb_counts_check.log`).*

## 1. Is the export feasible as specified?

Yes. Nothing in it needs data we do not have on ccn2. What needs joining:

- **Part of speech: not in the judged table.** `tokens_2026.2_judged.csv` has `video_id,
  token_id, speaker, spacy_token_text, spacy_token_lemma, spacy_is_punct, part, kchi_score,
  kchi_heard, kchi_said`. The two transcript tables have `spacy_pos` and join one to one on
  `(video_id, token_id)`.
- **Child and age: not in the judged table.** Child comes from the `video_id` prefix through
  the private key (`id_key.csv`, the same `bvNN` pseudonyms as the first export). Age needs the
  first export's rule (recording date minus rounded date of birth, months = days / 30.44) so
  that it matches `cdi_admins.csv`; I have not yet checked that the birth-date file covers the
  new recordings' children (they should all be in 2026.1).
- `n_rec_acc50`, the rejected-token file by heard speaker, and `hours_lb` (sum of each
  recording's last word time, as before) are all straightforward.
- `multi_child_home` exists for the 23 children of pilot 2, from 2026.1 recordings.

Things that will differ from the first export, so `n_labelled` will not reproduce it:

- The speaker labels are the corrected ones (2.9% of 2026.1 words changed label), and the
  recordings new in 2026.2 are added (they hold 55% of the accepted verb tokens at 18+).
- The judge saw only child-labelled words that are alphabetic, have times and last 3 s or
  less. 132,194 of 1,971,226 child-labelled tokens (6.7%) have no judgment. `n_labelled`
  should be defined on judged words, or carry a second column for unjudged ones.
- The private key has 24 children; the first export had 23. I have not traced the 24th.

## 2. Do the judge's errors depend on word frequency or on how often the child uses the word?

Not known before today. A quick look at the coded clips (first coder; released layer; not
designed for this question):

- **Verbs against other words, batch 4 at 18+:** 58 clips are tagged verb or auxiliary. 41% are
  true, the layer accepts 20, 19 of the 20 are true (95%), and it keeps 79% of the true ones.
  Other words (171 clips): 85% and 80%.
- **Word frequency (thirds of the batch by how common the word is in child-labelled speech):**
  precision 82%, 100%, 82%; recall 82%, 75%, 82%. No trend.
- **How often the child uses the lemma** (accepted tokens of that lemma for that child within
  3 months either side), accepted clips of batches 2 and 4 together: true in 4 of 5 (0-1
  tokens), 17 of 20 (2-4), 26 of 34 (5-19), 81 of 90 (20+). For accepted verb clips only: 1 of
  1, 9 of 10, 13 of 17, 37 of 41. No clear trend, and almost nothing at the rare end.
- The base rate does depend on it: among all batch 4 clips (accepted or not), 21% are true
  when the child has 0-1 accepted tokens of the lemma, 61% when the child has 20 or more.
  Recall by the same split is 50% (4 of 8), 75%, 76%, 85%, but the split is defined by
  accepted tokens, so a rejected true word pushes itself into a lower group; do not read that
  as measured.
- **Batch 2 (CDI verbs at 22+, 94 clips still in the layer):** precision 84%, recall 84%.
  Verbs the parent had not ticked: 23 of 25 accepted clips true (92%); ticked: 18 of 24 (75%).

So: no sign that precision falls for rarer words, but a random sample of tokens holds almost no
single-occurrence types (5 accepted clips, 1 of them a verb). The question the note raises is
open.

## 3. How much is there?

Children in the key (24), 18 months and over, both parts of 2026.2. "Verb" = tagged VERB or AUX
with a lower-cased spaCy lemma in `verb_lexicon.csv`; overregularised forms not mapped.

- Child-labelled words 1,223,828, accepted 619,394. Verb tokens 233,704; **accepted at 50:
  113,706 (49%)**, at 90: 96,834. 51,023 are from 2026.1 recordings, 62,683 from the new ones.
- Per child (min, quartiles, max): 32, 870, 2,573, 6,424, 28,341. 15 children have 1,000 or
  more; 2 have fewer than 200.
- **Words & Sentences administrations: 73, from 22 children** (72 at 18+ months). Accepted verb
  tokens within two months either side (five months of age): 500+ for 31, **1,000+ for 22 (11
  children)**, 2,000+ for 9. Within one month either side: 23, 11 (6 children), 5. Median 307
  and 189.
- Token month here is the floor of the age used for the judge frame, which may differ by a
  month at the edges from the first export's rule.

## 4. Warnings for type-level counts

- **A third of the types rest on one token.** At 18+ there are 4,542 child-by-lemma verb types
  with an accepted token. 34% have exactly one accepted token, 28% have 2 to 4, 37% have 5 or
  more; 41% are seen in one recording only. One-token types hold 1% of accepted verb tokens.
  Token precision is therefore an average over frequent types and says almost nothing about
  the 1,544 single-token types.
- **False tokens outnumber single-token types.** Arithmetic, not a measurement: 5 to 13% of
  113,706 accepted verb tokens is roughly 6,000 to 15,000 false ones, several times the 1,544
  single-token types. Even if most false tokens fall on verbs the child does say, the rest
  could be a large share of the singletons.
- **What a false accept is.** Of 13 false accepts at 18+, 7 were the target child saying
  something else, 3 another child, 3 a child the coder could not place. The first kind makes
  false types; the second makes types that are real for a sibling. Precision is 79% in homes
  with siblings against 93% without.
- **The judge thins rare types.** It keeps 66% of all labelled child-by-lemma verb types, and
  33% of those with one labelled token. Whether the lost ones were real is unknown, so a
  detection curve fitted on frequent checklist verbs may not transfer, as the note says.
- **The same decision is not stable.** About 8% of words flip between accept and reject when
  judged again in a different group of eight (kappa 0.81). For a one-token type that is an 8%
  chance of appearing or vanishing on a rerun. Cut-off 90 against 50 is a cheap partial check
  (4,233 types against 4,542), but scores are nearly all-or-none, so it is not a second pass.
- **End-to-end recall is about half.** Of 80 words a coder heard the target child say at 18+,
  51% [28%, 69%] ended up accepted (81% transcribed, 70% also labelled as the child). Absence
  of a verb is weak evidence.
- **Imitation is not coded.** An accepted token can be the child repeating a verb an adult just
  said. Parents had not ticked the verb for about half of the batch 2 child-verb pairs a coder
  confirmed (26 of 51).
- **Not validated:** under 18 months, the recordings new in 2026.2 (55% of the accepted verb
  tokens above), children without CDIs, and words over 3 s.
- **A unit to check before the export.** The judge scored one transcript row; the first export
  counted spaCy tokens from the same kind of table. Rows are unique on `(video_id, token_id)`
  in both tables, so they agree, but I have not checked how contractions are tagged.
