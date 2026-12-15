# Hangwatch Demo Video Credits & Production Notes

## Footage Sources (100% Real Captures)
- **Live QNX 8.0 target terminal session**: Recorded directly against the QNX 8.0 QEMU x86_64 target via `script(1)` at 96x28 (`video/take.typescript` + `video/take.timing`) running `scripts/video/take.sh`, rendered at 1920x1080 / 30 fps (32 px monospace) with `pyte` and Pillow.
- **Interactive web views**: Captured live at 1920x1080 in Chromium via Playwright from the repository's final `docs/` pages (`index.html`, `live.html?present=1&speed=2&t=8`, `system_hostage.html`) backed by real QNX 8.0 captures in `samples/`.
- **Public evidence & ecosystem pages**: Captured live from GitHub (`docs/evidence/MATRIX.md` and `qnx/codelabs` PR #163 Files tab) with GitHub header/footer chrome and logos removed.

## Audio & Captions
- **Narration**: Synthesized offline with Windows built-in `System.Speech.Synthesis` (`Microsoft David Desktop`, rate `-1`, 150 ms SSML sentence pauses) from `docs/VIDEO_SCRIPT.md`.
- **Music**: None (no copyrighted or third-party music used).
- **Silent master & subtitles**: `video/hangwatch_demo_silent.mp4` (burned-in captions, no voice track) and `video/captions.srt` are built in lockstep with `video/hangwatch_demo.mp4`.

## Tools & Libraries
- Python 3.13, Playwright (Chromium), `pyte`, Pillow, FFmpeg (H.264 / AAC).
- Monospace terminal font: Windows system Consolas / Cascadia Mono.
- Caption font: Windows system Segoe UI Semibold.

## Trademark & Rule Compliance
- Zero company logos and zero third-party trademarks shown as graphics (no QNX logo, no GitHub octocat).
- QNX is a trademark of BlackBerry Limited. Hangwatch is an independent project and is not affiliated with or endorsed by BlackBerry/QNX.
