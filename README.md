# Xbox Guitar Hero playback QA

This project runs cloud analysis of scored Xbox Series S gameplay captured from Twitch. The NAS holds the original recordings. The baseline suite covers two songs in each of ten U.S. PS2 Guitar Hero titles across the available guitar difficulties.

## Capture and release

1. Record each song/difficulty from a fresh game launch and on repeat. Preserve the Xbox settings used for the take. Record the selected passage, difficulty, positive in-game result and SHA-256 of the clip.
2. Verify every original on the NAS before releasing the baseline to cloud workers. A title screen, an unscored pass or a take missing audio stays pending.
3. Analyze the complete collection on Linux cloud runners. Each recording retains its source cadence. Align equivalent passages by note or audio events, record the emulator overlays and give each observation a timestamp in the source clip. Mark capture gaps, changes of scene and uncertain readings explicitly.
4. File a separate issue for each reproducible problem. Attach the relevant clip and time range, affected song/difficulty, settings revision and instructions for reproducing it. Group repeated sightings of the same defect in the same issue. Use a control case to distinguish game behavior from Twitch encoding.
5. Apply one candidate fix in the affected game's profile, replay the failing passage and its same-session repeat, then run neighboring difficulties and a previously passing title. Close the issue after the new footage and measurements meet that issue's acceptance criteria. Preserve the prior profile for rollback.

A synthetic audiovisual preflight can run at any time. The baseline analysis workflow requires the complete capture manifest. The timing of a physical guitar, television or soundbar requires a separate measurement at the device.

The [hosted Colab notebook](https://colab.research.google.com/github/jskrif/xbox-guitar-hero-playback-qa/blob/main/Cloud_Playback_QA.ipynb) runs the same analyzer when GitHub Actions is unavailable. Start with its synthetic test. The footage cell waits for a complete baseline release.
