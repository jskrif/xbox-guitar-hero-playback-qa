# Fix and regression plan

## While recordings arrive

The Xbox records short scored passages from the retail game discs to the NAS. The Mac checks capture identity, positive in-game input, media readability and the checksum. The cloud analyzer reviews each verified recording as it arrives. Between cases, apply and verify evidence-backed navigation and overlay improvements.

## Final coverage reconciliation

The first pass requires 20 Expert song cases with a distinct cold and warm recording each. Lower-difficulty takes remain in the archive. Full-matrix releases can still use the original 90-pair gate. The cloud worker checks the release inventory first and matches each downloaded clip against its NAS checksum. Process the games in separate jobs so one failed download or decoder job can be retried independently. Keep timestamps, event reports and short evidence clips with their original case identifiers.

## Limited settings changes during collection

Run the scheduled Expert pass by default. An early gameplay change is limited to a settings correction when the same defect is confirmed in different songs and a specific setting clearly explains it. Log isolated, uncertain and code-level findings for later. Runner navigation and replay overlay improvements can still be adopted between tests.

## Triage and fix order

1. Review detector candidates in the original recording. Classify whether they occur during loading, menu transitions or scored play. Check the note highway, surrounding stage and audio against the same passage on the repeat. A still menu, an intentional lighting cue or a Twitch discontinuity needs a different interpretation from an emulator slowdown.
2. Prioritize confirmed interruptions to music, input or note motion during gameplay, followed by reproducible rendering defects and menu-only defects. File each distinct defect in this repository. Include affected titles, settings and timestamps. Keep unconfirmed observations in the run report.
3. Immediately before each fix, stop at its verified reproduction point. Use save_checkpoint with purpose pre-fix in a fresh issue evidence folder. Verify the Xbox slot and immutable NAS state, then record the receipt with the game serial, section, difficulty and settings revision. Apply the fix only after that check succeeds. Restore the matching checkpoint for the regression and verify the screen. Use a fresh launch when the patch requires initialization or the test measures startup. During collection, change only the identified setting. Retain the frozen original and record the exact delta. If a signature points to the capture path, verify it on the console before altering the emulator. Avoid changing controller timing to compensate for dropped game frames.
4. Replay the same chart, passage and difficulty with the same recorded input sequence and capture route. Use a fresh launch if the change requires initialization. Rerun only the affected song and retain the original, the regression recording and the settings diff.
5. When the matched replay verifies the documented defect has disappeared, use the accepted revision for the remaining applicable cases and label their receipts. Earlier videos keep their original revision. If the comparison fails, keep the issue open and revert or revise the change.

The measured Twitch cadence determines the smallest visible visual interval. Physical strum-to-display and strum-to-speaker latency require a common-clock measurement at the guitar and TV.
