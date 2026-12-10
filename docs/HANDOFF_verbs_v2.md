# Handoff: verb counts from the judged child-speech layer (export v2)

*Drafted with Claude Fable 5.2; not yet reviewed by a human.*

For the session that can read the judged BabyView tokens on ccn2
(`judge/full_2026_2/handoff_vocab/tokens_2026.2_judged.csv`). The analysis session must not
read transcripts. It needs the aggregates below, in `data/babyview/v2/`, in the same spirit as
`docs/HANDOFF.md`: whitelisted verb lemmas only, nothing finer than child by month.

## Why a second export

The first export (`data/babyview/`, 2026-11-20) used every token labelled as the key child.
At 12 months and under that gave 41.5 verb tokens per hour from children who say no verbs, and
verbs the parent had not ticked appeared 50–65% of the time. The judged layer now reports, at
18 months and over, precision 87% and recall 80% against a human coder, with about half of the
child's words surviving end to end (`docs/babyview/README.md`, batch 4). That may be enough for
the paired analysis. The checks at the end of this note decide.

## Files wanted

All restricted to whitelisted lemmas (`docs/verb_lexicon.csv`), verbs and auxiliaries by the
tagger's part of speech, with overregularised forms mapped as `docs/babyview_export.py` does.

1. `child_verb_counts.csv`: `child_id, age_month, lemma, n_labelled, n_acc50, n_acc90, n_rec_acc50`
   - `n_labelled`: tokens labelled as the key child (the old definition, for comparison)
   - `n_acc50`, `n_acc90`: of those, tokens the judge scored at least 50, and at least 90
   - `n_rec_acc50`: number of distinct recordings with at least one token scored 50 or more.
     This allows a "seen in two or more recordings" rule for counting a type.
2. `child_verb_forms.csv`: `child_id, age_month, form, lemma, n_labelled, n_acc50`, for irregular
   verbs only, as before.
3. `child_totals.csv`: `child_id, age_month, n_tokens_labelled, n_tokens_acc50, n_verb_acc50,
   n_recordings, hours_lb, multi_child_home`.
4. `rejected_verb_counts.csv`: `child_id, age_month, lemma, heard, n`, where `heard` is the
   judge's speaker for rejected tokens (adult, other child, target child, media). This shows
   what the leaked stream looks like.
5. `input_verb_counts.csv`: as before (all other speakers, by child and lemma).
6. `manifest.json`: counts, the judge cut-offs used, the release, the date.

Use the same pseudonyms as the first export so the CDI files still join. All 51 children are
welcome; the 23 with CDIs are the ones that matter.

Please also report, as numbers in the manifest or a short note:

- accepted verb tokens per hour at 12 months and under, by child (the leak floor after judging);
- how many CDI Words & Sentences administrations have at least 500, 1,000 and 2,000 accepted
  verb tokens within two months.

## One more listening batch, if coder time allows

The verb question is about **types**, and rare types matter most. Token precision of 87% does
not say how often a verb seen once for a child is real. A wrong word written over a child's
vocalisation is a new, false type. Proposed batch:

- accepted (score 50+) verb tokens at 18 months and over, from the 23 children with CDIs;
- stratified by how many accepted tokens of that lemma the child has in a six-month window:
  exactly 1, 2 to 4, 5 or more; about 60 clips per stratum;
- within each stratum, half on the CDI verb checklist and half off it;
- coded as in batch 4 (target-child word or not).

The quantity wanted is the share of single-occurrence verb types that are real. If it is high
(say 80% or more), single occurrences can be used. If not, the analysis will count a type only
when it appears in two or more recordings, and that rule's precision should be checked on the
"2 to 4" stratum.

## What the analysis session will do with the export

In order, stopping if a check fails:

1. **Leak check.** Accepted verb tokens per hour at 12 months and under should be close to zero.
2. **Paired check.** For CDI administrations with enough accepted tokens, compare how often a
   checklist verb is attributed to the child when the parent ticked it and when not. Before,
   this was 78% against 60%. The gap should widen substantially. It will not reach zero on the
   unticked side, because the batch 2 listening found parents miss verbs (the child said the
   verb in at least one clip for 26 of 51 unticked child-verb pairs).
3. **Detection curve.** Among ticked verbs, fit the chance of seeing a known verb in m accepted
   tokens as a function of its input frequency (`sims/paired_calibration.py`).
4. **Estimates with uncertainty** of verbs known and irregular verbs known per child and
   administration, under both the single-occurrence and the two-recordings rule.
5. **Growth check.** The estimate must rise with age within child and with CDI score across
   children. The transcript-only estimators failed this.
6. **Onset.** Overregularisation onset comes from the CDI's overregularised-forms section, not
   from transcripts: the recogniser normalises such forms and the keyword search did not find
   them (`docs/babyview/README.md`, Aim 2).

## Known limits, stated in advance

- **Recall may depend on the word.** If the recogniser or the judge loses rare or poorly
  articulated verbs more often, a detection curve fitted on checklist verbs (mostly frequent)
  will overstate detection for rare verbs and the total will come out low.
- **Homes with siblings.** Precision is 79% there against 93% in single-child homes. Report
  results separately by `multi_child_home`.
- **Under 18 months is unvalidated.** It will be used only for the leak check.
- **The estimate of total verbs will be wide.** In simulation with 5 to 20 paired children the
  10th-to-90th percentile range was roughly 0.8 to 1.5 times the truth, under favourable
  assumptions.
