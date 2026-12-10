# BabyView verb counts, export v2 (from the judged child-speech layer)

*Drafted with Claude Fable 5.2; not yet reviewed by a human. Made 2026-12-10 by
`docs/babyview/47_verb_export_v2.py`, to the specification in `docs/HANDOFF_verbs_v2.md`.*

Aggregate counts only: whitelisted verb lemmas (`docs/verb_lexicon.csv`) per pseudonymous child
and month of age. Same `bvNN` pseudonyms as `data/babyview/`, so the CDI files there still join.
24 children, 521 child-months, ages 2 to 52 months, BabyView 2026.2.

| File | Columns |
|---|---|
| `child_verb_counts.csv` | `child_id, age_month, lemma, n_labelled, n_judged, n_acc50, n_acc90, n_rec_acc50` |
| `child_verb_forms.csv` | `child_id, age_month, form, lemma, n_labelled, n_acc50` (irregular verbs only) |
| `child_totals.csv` | `child_id, age_month, n_tokens_labelled, n_tokens_judged, n_tokens_acc50, n_verb_labelled, n_verb_acc50, n_verb_acc90, n_recordings, n_recordings_child, hours_lb, multi_child_home` |
| `rejected_verb_counts.csv` | `child_id, age_month, lemma, heard, n` |
| `input_verb_counts.csv` | `child_id, lemma, n` (all other speakers) |
| `manifest.json` | counts, cut-offs, source checksums, notes, and the two numbers the hand-off asked for |

- `n_labelled`: tokens labelled as the key child. `n_judged`: of those, tokens the judge scored
  (6.5% were never sent: not alphabetic, no times, or over 3 s). `n_acc50`, `n_acc90`: scored at
  least 50, at least 90. `n_rec_acc50`: distinct recordings with a token scored 50 or more.
- `heard`: who the judge heard for a rejected token (`adult`, `other_child`, `target_child`,
  `media`, `none_or_unclear`).
- `child_totals.csv` has a row for every child-month with a recording, including months with no
  child-labelled word. `n_recordings` counts recordings with any word; `n_recordings_child`
  those with a child-labelled word (the first export's definition).
- `multi_child_home`: 1 for the 12 children whose homes the voice-type rerun calls multi-child,
  0 for 11, blank for `bv13`.

**Differences from the first export.** Speaker labels are the corrected ones, and recordings new
in 2026.2 are added (112 more child-months). On the first export's recordings and children the
labelled counts are close: 915,429 child tokens against 902,201, and 168,389 whitelisted verb
tokens against 168,273. `bv13` is new here: it had no date of birth in the first export's
source, and its age now comes from the registry. It has two CDI administrations that are not in
`data/babyview/cdi_admins.csv`.

**Limits.** The judge is validated against a human coder at 18 months and over on 2026.1
recordings only (`docs/babyview/README.md`, "Batch 4 scored"). Read
`docs/HANDOFF_verbs_v2_reply.md` before using accepted tokens for type-level counts.
