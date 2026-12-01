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

## Batch 3: which child is speaking? (added 2026-11-30)

*This section drafted with Claude Fable 5.2; not yet reviewed by a human.*

A third set of 120 clips, `s001.wav` to `s120.wav`, with its own sheet. These clips are
longer, about 10 s: the target word with 5 s of context on each side, so that you can compare
voices. The task is shorter than before. There are only two things to code per row.

1. **`speaker`**: who is talking during the target window (`target_start_s` to
   `target_end_s`)? Use the same codes as above (`CHI`, `OTHER_CHILD`, `ADULT_F`, `ADULT_M`,
   `OVERLAP_CHI_ADULT`, `MEDIA`, `NONE`, `UNCLEAR`), plus two new ones:
   - `OVERLAP_CHI_OTHER_CHILD` the target child and another child at the same time
   - `CHILD_UNSURE` a child is talking, but you can't tell whether it is the target child.
     Use this freely. Don't guess between `CHI` and `OTHER_CHILD`.
2. **`other_child_in_clip`**: can you hear a child other than the target child anywhere in
   the clip? `YES`, `NO` or `UNSURE`.

`asr_word` is there only to help you find the moment. It may be wrong, and you don't need to
judge it. There are no `speech_type`, `word_match` or `irregular_form` columns.

**Telling the children apart.** The target child wears the camera, so their voice is usually
the closest and loudest, and you may hear their breathing or clothing noise with it. Listen
to the whole clip and compare the voices before deciding. The children in this batch are
about two years old or older; a clearly older-sounding child is probably a sibling.

Put your initials in **`coder`**. 31 rows have `double_code = TRUE`. Expect 30–40 minutes.

On ccn2 the batch is in `/data2/mcfrank/tp_babyview/listening/batch3/` (`clips/`,
`sheet.csv`). On Drive the clips are in eight zips in the same folder
(`batch3_clips_part1of8` to `batch3_clips_part8of8`) and the sheet is the
`coding_sheet_batch3` Google Sheet. The same data rules apply.
