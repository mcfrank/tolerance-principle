# Plan: how far can we trust speech labelled as the child?

*Drafted with Claude Opus 5.5; not yet reviewed by a human. This replaces the plan of
2026-12-01 (see git history). The checks are stated before any batch 4 codes exist.*

## Bottom line

Batch 4 is drawn (2026-12-02; see the README) and not yet coded. It is one round of
listening, about 4 to 5 hours for one coder. It answers three
questions:

1. **18 months and over:** how often is a child-labelled word right, and how well does Argon
   (Gemini 4 Argon) sort right from wrong?
2. **12 to 18 months:** which children have any usable speech?
3. **18 months and over:** how many of the child's words does the transcript miss?

It covers all words, not only verbs.

## Why this plan is smaller than the last one

| What we learned | What it changes |
|---|---|
| Under 18 months, very few child-labelled words are right, whichever system we use. | Don't estimate one accuracy for babies. Test each child. |
| Argon's judging helped in batch 2 (14 children, verbs): F1 84%, against 67% for trusting every word. | Test Argon as a judge on fresh words. |
| The paper's snippets over 18 months are 81% one child. | Don't choose between systems with them. |
| In multi-child homes, siblings are labelled as the target child. | Keep the sibling check in the coding. |

## What gets coded

| Part | Size | Who | How chosen |
|---|---|---|---|
| **A. Judge check** | 240 clips, 60 in each age band: 18–22, 22–26, 26–30, 30+ months | Everyone with speech at that age | Random words labelled as the child, spread evenly over children. Argon's answer plays no part in the choice. |
| **B. Under 18 months** | 137 clips, up to 7 per child, at 12–18 months | 22 children | Random among words Argon accepts, out of a pool of 100 random words per child. |
| **C. Missed words** | 40 ten-second windows at 18+ months, 10 per age band | Up to 2 windows per child per band | 8 windows per band where the classifier hears the child, 2 where it does not. |

- Words over 3 s long, and words in batches 1 and 2, are left out.
- Clips carry 5 s either side so that voices can be compared. Windows carry 3 s.
- Coders see neither age nor Argon's answer. Parts A and B are mixed in one sheet.
- A second coder codes 20% of clips and windows independently.

**Settings fixed in advance.** Argon gets 3 s either side, the informed prompt, and accepts a
word at a confidence of 50 or more. These were chosen on the paper's snippets, so batch 4 is
their first real test.

## What we report

- **Precision:** of child-labelled words, the share the target child said. Split the rest
  into not a child, another child, right child with no word, right child with another word.
- **Recall:** of the words the child said in the windows, the share that were transcribed and
  labelled as the child.
- **F1** for accepting every word, and for Argon as judge.
- All by age band, as percentages with intervals from resampling children. Part A is also
  reported weighted to all words, using each child's word count.
- **Coder agreement:** kappa on the double-coded 20%. Batch 1's unfinished double-coding is
  included in this.

## Checks, stated in advance

1. **Judge helps:** Argon's F1 beats accepting every word, for the pooled 18+ clips.
2. **Good enough:** at 22+ months, some cut keeps at least half the words at 90% right or
   better. (This bar is a placeholder. Mike should set it.)
3. **Coders agree:** kappa of at least 0.6 on "target child said this word". If not, we fix
   the instructions before trusting any figure.
4. **Children under 18 months:** a child is called usable if at least 3 of its 7 accepted
   clips are real. With 7 clips this is a rough screen; children with fewer accepted clips
   cannot be called either way.

## What this will not tell us

- **Who is usable from parent reports.** We do not choose children by their CDI, because the
  vocabulary project compares against it.
- **False positives among words Argon rejects under 18 months.** Part B codes accepted words
  only, so it finds children with usable speech but cannot say how much Argon threw away.
- **Words that are very rare.** 240 clips cannot give error rates for single words.
- **Other children.** Only the 23 children with CDIs have classifier scores.
- **Precise recall.** 40 windows is a first look.

## Order of work

1. Coders finish the double-coding for batch 1 (51 rows).
2. Batch 4 clips (A and B), then windows (C).
3. Score, and report the numbers above.
