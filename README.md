# Mossy Hollow Friends

An automated YouTube Shorts channel for English-speaking kids: a new ~30-second wordless
3D-animated story about seven forest animal friends every day.

- `docs/BIBLE.md`: the show (cast, look and sound, story engine, safety, metadata).
- `docs/PIPELINE.md`: the runbook the scheduled runs follow (story → Higgsfield keyframes and
  clips → ffmpeg assembly → Metricool schedule → dashboard log), with self-repair steps.
- `config/channel.json`: channel copy, IDs, upload slots, production tiers, scheduled tasks.
- `scripts/assemble.py`: joins clips into a 1080x1920 Short at -14 LUFS, with preview, thumbnail and QC frames.
- `scripts/slot.py`: picks the upload slot a run should fill.
- `dashboard/index.html`: the private control page (published as a Claude artifact).
- `assets/`: the cast reference image, character sheets and portraits.
- `episodes/<date>/story.json`: each episode's spec.
