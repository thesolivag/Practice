#!/usr/bin/env python3
"""Pull the frames that matter out of a course video, at full resolution.

Blind grids waste study time: most seconds of a lesson show the same chart.
So: sample the video cheaply (1 frame / `--probe` s, tiny grayscale), keep a moment when the screen changed
(new chart, new drawing, new label) or when `--max-gap` seconds passed, and then cut ONLY those moments at the
source's native resolution. The file name carries the second, so a frame can be paired with the transcript.

    python3 kk_frames.py VIDEO.mp4 OUT_DIR [--probe 4] [--thr 1.2] [--max-gap 45] [--min-gap 6]

Writes OUT_DIR/f_<sec:05d>.jpg (q=2, native size) and OUT_DIR/index.json
([{"t": sec, "diff": score, "why": "change"|"gap"}]). Needs ffmpeg + numpy.
"""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

W, H = 192, 108  # probe size (grayscale)


def probe_frames(video, step):
    cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps=1/{step},scale={W}:{H},format=gray",
           "-f", "rawvideo", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = W * H
    i = 0
    while True:
        buf = p.stdout.read(n)
        if len(buf) < n:
            break
        yield i * step, np.frombuffer(buf, dtype=np.uint8).astype(np.float32)
        i += 1
    p.wait()


def select(video, step, thr, max_gap, min_gap):
    kept, last_t, last = [], None, None
    for t, f in probe_frames(video, step):
        if last is None:
            kept.append({"t": t, "diff": 0.0, "why": "first"})
            last_t, last = t, f
            continue
        d = float(np.abs(f - last).mean())
        gap = t - last_t
        if (d >= thr and gap >= min_gap) or gap >= max_gap:
            kept.append({"t": t, "diff": round(d, 2), "why": "change" if d >= thr else "gap"})
            last_t, last = t, f
    return kept


def cut(video, out, kept):
    for k in kept:
        dst = out / f"f_{int(k['t']):05d}.jpg"
        if dst.exists():
            continue
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(k["t"]), "-i", str(video), "-frames:v", "1",
                        "-q:v", "2", str(dst)], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("--probe", type=float, default=4)
    ap.add_argument("--thr", type=float, default=1.2)
    ap.add_argument("--max-gap", type=float, default=45)
    ap.add_argument("--min-gap", type=float, default=6)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    kept = select(a.video, a.probe, a.thr, a.max_gap, a.min_gap)
    (out / "index.json").write_text(json.dumps(kept))
    cut(a.video, out, kept)
    print(f"{Path(a.video).name}: kept {len(kept)} frames "
          f"({sum(k['why'] == 'change' for k in kept)} change, {sum(k['why'] == 'gap' for k in kept)} gap)")


if __name__ == "__main__":
    main()
