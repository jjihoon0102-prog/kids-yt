#!/usr/bin/env python3
"""Assemble episode clips into one YouTube Short.

Runs locally or in the Higgsfield sandbox (needs ffmpeg + curl).
Set MIN_DUR=14 for a single-clip (lite) episode.
Usage: python3 assemble.py OUT.mp4 CLIP_URL_OR_PATH [CLIP ...]

- downloads clips (http/https) or uses local paths
- joins them with a short crossfade (video + audio)
- scales/pads to 1080x1920 @30fps, H.264 high, AAC 48k
- loudness-normalises to -14 LUFS (YouTube reference)
- writes OUT_preview.mp4 (540x960) and OUT_thumb.jpg for the dashboard
- writes QC frames (qc_<clip>_<t>.jpg, 360px wide) for a visual check
- prints one JSON line with duration, size and checks
"""
import json
import os
import subprocess
import sys

XFADE = 0.35


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def probe(path):
    out = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    has_audio = any(s.get("codec_type") == "audio" for s in out["streams"])
    v = next(s for s in out["streams"] if s.get("codec_type") == "video")
    return float(out["format"]["duration"]), has_audio, int(v["width"]), int(v["height"])


def main():
    out, srcs = sys.argv[1], sys.argv[2:]
    if not srcs:
        sys.exit("need at least one clip")
    work = os.path.dirname(os.path.abspath(out)) or "."
    clips = []
    for i, s in enumerate(srcs):
        p = s
        if s.startswith("http"):
            p = os.path.join(work, f"clip{i}.mp4")
            subprocess.run(["curl", "-sfL", "--retry", "3", "-o", p, s], check=True)
        d, a, w, h = probe(p)
        clips.append({"path": p, "dur": d, "audio": a, "w": w, "h": h})

    inputs, parts = [], []
    for i, c in enumerate(clips):
        inputs += ["-i", c["path"]]
    for i, c in enumerate(clips):
        parts.append(
            f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=black,fps=30,format=yuv420p,setsar=1[v{i}]"
        )
        if c["audio"]:
            parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
        else:
            parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{c['dur']:.3f}[a{i}]")

    vlast, alast, offset = "v0", "a0", clips[0]["dur"]
    for i in range(1, len(clips)):
        off = offset - XFADE
        parts.append(f"[{vlast}][v{i}]xfade=transition=fade:duration={XFADE}:offset={off:.3f}[vx{i}]")
        parts.append(f"[{alast}][a{i}]acrossfade=d={XFADE}[ax{i}]")
        vlast, alast = f"vx{i}", f"ax{i}"
        offset = off + clips[i]["dur"]
    parts.append(f"[{alast}]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]")

    cmd = ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(parts),
           "-map", f"[{vlast}]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "9M", "-bufsize", "18M", "-profile:v", "high",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", out]
    subprocess.run(cmd, check=True)

    dur, has_audio, w, h = probe(out)
    preview = os.path.splitext(out)[0] + "_preview.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out, "-vf", "scale=540:960", "-c:v", "libx264",
                    "-preset", "fast", "-crf", "28", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
                    preview], check=True)
    thumb = os.path.splitext(out)[0] + "_thumb.jpg"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.0", "-i", out, "-frames:v", "1",
                    "-vf", "scale=540:-2", "-q:v", "3", thumb], check=True)
    qc = []
    for t in [0.5, dur * 0.25, dur * 0.5, dur * 0.75, max(dur - 0.5, 0)]:
        f = os.path.join(work, f"qc_{int(t*10):04d}.jpg")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", out, "-frames:v", "1",
                        "-vf", "scale=360:-2", "-q:v", "4", f], check=True)
        qc.append(f)
    vol = subprocess.run(["ffmpeg", "-i", out, "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    mean = next((l.split(":")[1].strip() for l in vol.splitlines() if "mean_volume" in l), "n/a")
    print(json.dumps({
        "out": out, "preview": preview, "thumb": thumb, "duration": round(dur, 2), "size_bytes": os.path.getsize(out),
        "width": w, "height": h, "has_audio": has_audio, "mean_volume": mean,
        "clips": [{"dur": round(c["dur"], 2), "audio": c["audio"], "w": c["w"], "h": c["h"]} for c in clips],
        "qc_frames": qc,
        "ok": has_audio and float(os.environ.get("MIN_DUR", "20")) <= dur <= 60 and (w, h) == (1080, 1920),
    }))


if __name__ == "__main__":
    main()
