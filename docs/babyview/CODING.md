# BabyView listening check: coder instructions

*Drafted with Claude Opus 5.5; not yet reviewed by a human.*

You will hear short clips from BabyView home recordings, made by a camera worn by a young
child (the **target child**). Each clip is about 3 s long: a target word with 1.5 s of
context on either side. The sheet gives the target window as `target_start_s` /
`target_end_s` within the clip. Listen as many times as you need.

**Data rules:** BabyView audio is restricted. The clips and the sheet live on ccn2
(`/data2/mcfrank/tp_babyview/listening/`) and in the Stanford Google Drive folder
`babyview-babar-check`. Work from there. Don't copy them anywhere else, don't upload them
to any other service (including AI tools), and don't play them to anyone without BabyView
access. If you unzip the clips on your computer, delete them when you're done.

**On Drive:** the clips are in four zips (`clips_part1of3`, `clips_part2a_of3`, `clips_part2b_of3`,
`clips_part3of3`). Unzipped into one place, they give a `clips/` folder with `c001.wav` to
`c249.wav`, matching the sheet's `file` column. Code in the `coding_sheet` Google Sheet.

## For each row of the sheet (`coding_sheet` on Drive, `sheet.csv` on ccn2)

Code `speaker` and `speech_type` **before** you look at `asr_word`.

1. **`speaker`**: who is talking during the target window?
   - `CHI` target child (closest, loudest voice, usually)
   - `ADULT_F` / `ADULT_M` adult woman / man
   - `OTHER_CHILD` a different child
   - `OVERLAP_CHI_ADULT` target child and an adult at the same time
   - `MEDIA` TV, phone, toy, music
   - `NONE` no speech (noise, crying, laughing, breathing)
   - `UNCLEAR`
2. **`speech_type`** (only if speaker includes the target child):
   - `WORD` a recognisable word or words
   - `BABBLE` speech-like syllables, no recognisable word
   - `VOCAL` cry, laugh, squeal, grunt
   - `UNCLEAR`
3. Now read **`asr_word`** (what the automatic transcript says was said in the window).
   - **`word_match`**: `MATCH` (that word was said), `PARTIAL` (close, e.g. child form
     "dat" for "that"), `NO_MATCH`, or `UNCLEAR`. Judge whoever spoke, child or adult.
4. **`irregular_form`**: fill only if you hear, or the ASR word is, a form of an irregular
   verb (go, fall, eat, run, break, ...). Use `IRREG_PAST` (went, fell), `REGULARISED`
   (goed, falled, eated), `STEM` (go, fall), `OTHER` (going, goes, gone), or `UNCLEAR`.
5. **`what_said`** (optional): your best transcription of the target window, if it differs
   from `asr_word`.
6. Put your initials in **`coder`**. Rows with `double_code = TRUE` are coded
   independently by a second coder, who works in a separate copy of the sheet.

Expect about 250 clips, roughly 1.5–2 hours. A few clips are longer, up to about 17 s, when
the transcript's word timing is wide; code the target window only.

## Batch 2 (added 2026-11-29)

*This section drafted with Claude Fable 5.2; not yet reviewed by a human.*

A second set of 100 clips, `u001.wav` to `u100.wav`, with its own sheet. It is coded exactly
as above, with the same columns. On ccn2 it is in
`/data2/mcfrank/tp_babyview/listening/batch2/` (`clips/`, `sheet.csv`). On Drive the clips
are in two zips in the same folder (`batch2_clips_part1of2`, `batch2_clips_part2of2`) and the
sheet is the `coding_sheet_batch2` Google Sheet. Every target word in this batch is a verb, from children of about 20 months and older.
Expect about 45 minutes; 27 rows are marked for double coding.

## Batch 3 was withdrawn (2026-12-02)

Batch 3 (which child is speaking) was never coded. Batch 4 covers the same question.

## Batch 4: is it the child, and is it the word? (added 2026-12-02)

*This section drafted with Claude Opus 5.5; not yet reviewed by a human.*

There are two sheets.

### Sheet 1: clips (`x001.wav` onwards)

Each clip is one word, with 5 s of context on each side. Judge only the target window
(`target_start_s` to `target_end_s`); use the rest to compare voices.

1. **`speaker`**: who is talking during the target window? `CHI`, `OTHER_CHILD`, `ADULT_F`,
   `ADULT_M`, `OVERLAP_CHI_ADULT`, `OVERLAP_CHI_OTHER_CHILD`, `MEDIA`, `NONE`, `UNCLEAR`, or
   `CHILD_UNSURE` (a child, but you can't tell which). Use `CHILD_UNSURE` freely. Don't guess.
2. **`speech_type`** (only if the target child is talking): `WORD`, `BABBLE`, `VOCAL` or
   `UNCLEAR`. Code steps 1 and 2 **before** you look at `asr_word`.
3. **`word_match`**: now read `asr_word`. `MATCH` (that word was said), `PARTIAL` (close, for
   example "dat" for "that"), `NO_MATCH`, or `UNCLEAR`. Judge whoever spoke.
4. **`other_child_in_clip`**: can you hear another child anywhere in the clip? `YES`, `NO` or
   `UNSURE`.

Put your initials in `coder`. Rows with `double_code = TRUE` also go to the second coder, in a
separate copy of the sheet.

### Sheet 2: windows (`w001.wav` onwards)

Each file is a 10 s window with 3 s of context on each side. `window_start_s` and
`window_end_s` mark the window. `asr_words` lists the words the transcript has in it, numbered
(for example `1:go 2:mama`).

1. **`chi_words`**: the numbers of the listed words that the **target child** said, separated
   by commas. Leave blank if none.
2. **`chi_missing`**: how many more words the target child said in the window that are not
   listed. Count a repeated word each time. Count only real words, not babble.
3. **`other_child_in_clip`**: `YES`, `NO` or `UNSURE`.

The speaker codes and data rules are the same as before.

**On Drive:** FLAC sound files in 20 zips (`batch4_clips_part01of17` to `part17of17`,
`batch4_windows_part01of03` to `part03of03`), which unzip to `clips/` and `windows/`. The
sheets are `coding_sheet_batch4` and `coding_sheet_batch4_windows`. On ccn2 the same clips are
WAV files in `listening/batch4/`.

## Second coder (added 2026-12-02)

*This section drafted with Claude Opus 5.5; not yet reviewed by a human.*

The second coder works in the `second_coder_sheet` Google Sheet, which holds only the rows
marked for double coding: tabs `batch1` (51 rows), `batch2` (27), `batch4_clips` (75) and
`batch4_windows` (8). Follow the instructions above for each batch. Don't look at the first
coder's sheets.

## Batch 5: one word per clip (added 2026-12-11)

*This section drafted with Claude Fable 5.2; not yet reviewed by a human.*

661 clips, `h001.flac` to `h661.flac`, in one sheet. Each clip is one word from the transcript
with 5 s of context on each side. Judge only the target window (`target_start_s` to
`target_end_s`); use the rest to compare voices. It is coded like the batch 4 clips, with one
new column and without `other_child_in_clip`.

1. **`speaker`**: who is talking during the target window? `CHI`, `OTHER_CHILD`, `ADULT_F`,
   `ADULT_M`, `OVERLAP_CHI_ADULT`, `OVERLAP_CHI_OTHER_CHILD`, `MEDIA`, `NONE`, `UNCLEAR`, or
   `CHILD_UNSURE` (a child, but you can't tell which). Don't guess.
2. **`speech_type`** (only if the target child is talking): `WORD`, `BABBLE`, `VOCAL` or
   `UNCLEAR`. Code steps 1 and 2 **before** you look at `asr_word`.
3. **`word_match`**: now read `asr_word`. `MATCH` (that word was said), `PARTIAL` (the same
   word in a child's pronunciation, for example "dat" for "that"), `NO_MATCH` (a different
   word, even one that sounds similar, or no word), or `UNCLEAR`. Judge whoever spoke. A few
   rows have two words in `asr_word` (for example "ice cream"); treat them as one item.
4. **`repeats_adult`** (new): fill this only when the target child said the word (`MATCH` or
   `PARTIAL`). `YES` if an adult says the same word earlier in the clip, in the few seconds
   before the child does; otherwise `NO`.

Put your initials in `coder`. The first coder works in `coding_sheet_batch5`. The second coder
works in `coding_sheet_batch5_second`, which holds only the 100 rows marked for double coding.
Don't look at each other's sheets.

**On Drive:** FLAC sound files in 30 zips (`batch5_clips_part01of30` to `part30of30`), which
unzip to one `clips/` folder. On ccn2 the same clips are WAV files in `listening/batch5/`. The
data rules are the same as before.

This is the largest batch so far (about two hours of audio). It can be done in several
sittings; please note roughly how long it takes.
