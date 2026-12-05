# Changelog

## 0.1.1

- **Check for Updates works when GitHub is asked too often.** GitHub answers its update address only 60 times an hour per internet connection, and every family app and PR7-U count against the same 60 (PR7-U asks for all of them at once), so checks stopped at "GitHub couldn’t be reached (rate limit exceeded)". When GitHub says no, the newest release is now read from GitHub's web pages instead (its page, its files list and the notes from its CHANGELOG.md), which that limit doesn't cover; after a "rate limit" answer the pages are used straight away until GitHub resets. A download whose size the pages don't give is checked against its own length, so a broken one is still never run.

## 0.1.0

The first release: the EDIT and DELIVER pages (COLOR and AUDIO come next, as updates).

- EDIT: import media (video, sound, pictures) into the media pool and its bins; the timeline viewer with sound,
  J / K / L shuttle, frame steps, In / Out, loop; the timeline: drag media in, move, trim (ripple with the trim keys),
  blade (B, Ctrl+B), dissolves (Ctrl+T), snapping, linked selection, markers, extra tracks, zoom; the inspector's
  transform, opacity, volume and pan; Undo / Redo; save and open `.pr7ve` projects (double-click one to open it).
- DELIVER: presets YouTube 1080p, YouTube 4K, ProRes Master, H.265 Small, Audio Only, or Custom (MP4 / MOV / MKV /
  WAV; H.264, H.265, ProRes 422 HQ, AV1; AAC or 24-bit PCM; any size; quality). The whole timeline or the In / Out
  range. The render queue renders in the background with progress and time left; Open, Show in Folder, and Open in
  PR7-M when done. NVENC (NVIDIA) is used when the PC has it, the software encoder otherwise.
- Renders say their colour standard (BT.709 HD, BT.601 SD), so every player shows the same colours.
