# Fix and regression plan

## Before the last baseline clip

The Xbox records short scored passages from the retail game discs to the NAS. The Mac checks capture identity, positive in-game input, media readability and the checksum. The cloud analyzer can exercise generated audio and video while the real recordings accumulate.

## Once the baseline is complete

The release gate requires all 90 song/difficulty pairs, each with a distinct cold and warm recording. The cloud worker checks the release inventory first and matches each downloaded clip against its NAS checksum. Process the games in separate jobs so one failed download or decoder job can be retried independently. Keep timestamps, event reports and short evidence clips with their original case identifiers.

## Triage and fix order

1. Review detector candidates in the original recording. Classify whether they occur during loading, menu transitions or scored play. Check the note highway, surrounding stage and audio against the same passage on the repeat. A still menu, an intentional lighting cue or a Twitch discontinuity needs a different interpretation from an emulator slowdown.
2. Prioritize confirmed interruptions to music, input or note motion during gameplay, followed by reproducible rendering defects and menu-only defects. File each distinct defect in this repository. Include affected titles, settings and timestamps. Keep unconfirmed observations in the run report.
3. Immediately before each fix, stop at its verified reproduction point. Use save_checkpoint with purpose pre-fix in a fresh issue evidence folder. Verify the Xbox slot and immutable NAS state, then record the receipt with the game serial, section, difficulty and settings revision. Apply the fix only after that check succeeds. Restore the matching checkpoint for the regression and verify the screen. Use a fresh launch when the patch requires initialization or the test measures startup. Change the smallest setting or patch supported by the evidence. Retain the frozen original and record the exact delta. If a signature points to the capture path, verify it on the console before altering the emulator. Avoid changing controller timing to compensate for dropped game frames.
4. Replay the same chart, passage and difficulty with the same recorded input sequence and capture route. Run a fresh launch and an immediate repeat. Recheck a neighboring difficulty and a previously passing case. Retain both recordings and the settings diff. If a common emulator setting changes, run the affected titles again.
5. Close a defect only when the previously failing condition passes the acceptance criterion and the controls still pass. Publish the verified settings changes with rollback instructions. Report unresolved cases separately.

The measured Twitch cadence determines the smallest visible visual interval. Physical strum-to-display and strum-to-speaker latency require a common-clock measurement at the guitar and TV.
