# Pilot 2: full BabAR run, and the two corrections it is meant to scope

*Drafted with Claude Fable 5.2; not yet reviewed by a human. Written before any pilot 2
results were looked at, so the checks below are stated in advance.*

## Bottom line

Pilot 1 covered 106 recordings at two ages. Pilot 2 runs the speaker classifier (VTC 2.0) and
BabAR over every recording of the selected children and keeps BabAR's frame-level scores, so
later analyses need no rerun. It is meant to answer two questions:

1. **Aim 1:** can speaker-label errors be corrected statistically, so that detected verbs can
   be matched to CDI verbs?
2. **Aim 2:** can BabAR find overregularised forms the ASR never transcribed, with a
   false-alarm rate we can measure?

## What runs

`10_full_select.py` lists the recordings. `11_babar_full.py` (one worker per GPU, started by
`run_full.sh`) does, per recording:

- **VTC 2.0 rerun**, saving its per-frame class probabilities as well as its segments.
- **BabAR** over five kinds of segment: the rerun's key-child, other-child, female-adult and
  male-adult segments, and the stretches the existing transcript labels as the child.
- **Saved per segment:** BabAR's greedy phoneme string and its frame log-probabilities
  (50 frames per second).

Everything stays in `/data2/mcfrank/tp_babyview/p2` on ccn2. Only aggregates leave.

## Aim 1: correcting for speaker-label leakage

Speaker labels will always have errors. The proposal (Mike's) is to assume the confusions
are developmentally stable, estimate them where the answer is known, and correct.

**Model.** For a child, an age window and a verb v, the count of child-labelled tokens is

    K_v = (true child tokens of v) + λ · A_v + (invented tokens of v)

- **λ · A_v** is leakage: adult tokens of v labelled as the child. A_v is the adults' count
  of v in the same recordings.
- **Invented tokens** are ASR words written over child vocalisations. They follow the ASR's
  word habits, not what the adults said.

**Stability is checkable, so check it.** λ can be estimated three ways at each age:

1. **Young-infant null.** Under 12 months, every child-labelled verb token is leakage or
   invention.
2. **CDI-negative verbs.** For verbs the parent says the child does not produce, near the
   date of that CDI, child-labelled tokens are leakage or invention (or parent
   under-report).
3. **Acoustic.** The share of adult speech that the transcript labels as the child while
   the VTC rerun calls it adult, or BabAR returns nothing.

Stability holds if these agree and are flat with age, with λ expressed per adult token.
Pilot 1's figures (35% of child-labelled stretches look adult under 14 months, 14% at 26+)
are shares of child-labelled speech. They must fall as children talk more, so they say
nothing yet about stability.

**Why it might fail.** Infant-directed speech is higher-pitched and becomes less so with
age, which would lower λ. Overlapping speech rises as children talk, which would raise it.

**Go / no-go.** At matched adult frequency, corrected detections of CDI-positive verbs must
clearly exceed those of CDI-negative verbs. If they do not, matching is not worth doing.

## Aim 2: recall for overregularisations

Pilot 1 scored only tokens the ASR had already heard as a form of the irregular verb. A
child's "goed" transcribed as "good" was never tested.

**Approach.** Search BabAR's frame scores over all child-tagged audio for each regularised
form (keyword spotting), independent of the ASR.

**Controls for false alarms.**

- **Decoy forms:** strings matched to each target in length and phoneme make-up that are not
  overregularisations.
- **Young audio:** under 18 months, where overregularisation cannot occur.
- **Other speakers:** adult segments, and other-child segments (a sibling's "goed" labelled
  as the key child is a real risk).
- **Known look-alikes:** the stem followed by /d/ or /t/ ("go down", "eat it") and real-word
  neighbours of each target, scored as competing hypotheses.

**Signal test.** Target hits minus decoy hits must rise with age and be higher in children
whose parents report overregularising. A flat excess means no usable signal.

## Not in scope

No fine-tuning of BabAR or VTC, and no new diarisation system.
