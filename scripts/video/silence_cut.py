#!/usr/bin/env python3
"""無音カット: 動画から無音部分を見つけて詰める（FFmpegのみ使用）。

使い方:
  python3 silence_cut.py 入力.mp4 出力.mp4 [--db -35] [--min 0.5] [--pad 0.15] [--dry-run]

  --db      この音量(dB)より小さい部分を無音とみなす（既定 -35）
  --min     この秒数以上続く無音だけをカット対象にする（既定 0.5）
  --pad     カット位置の前後に残す余白の秒数（既定 0.15。切りすぎ防止）
  --dry-run 書き出さず、残す区間のリスト(JSON)だけ出す
"""
import argparse
import json
import re
import subprocess
import sys


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def duration(path):
    r = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", path])
    return float(r.stdout.strip())


def has_video(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
             "stream=codec_type", "-of", "csv=p=0", path])
    return "video" in r.stdout


def detect_silence(path, db, min_len):
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
             f"silencedetect=noise={db}dB:d={min_len}", "-f", "null", "-"])
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    total = duration(path)
    if len(starts) > len(ends):  # 最後まで無音
        ends.append(total)
    return list(zip(starts, ends)), total


def keep_segments(silences, total, pad):
    """無音の前後に pad 秒を残して、残す区間を作る。"""
    keep, cur = [], 0.0
    for s, e in silences:
        cut_s, cut_e = s + pad, e - pad
        if cut_e - cut_s <= 0:  # 余白を引くとカットする長さが残らない
            continue
        if cut_s > cur:
            keep.append((cur, cut_s))
        cur = cut_e
    if cur < total:
        keep.append((cur, total))
    return [(round(a, 3), round(b, 3)) for a, b in keep if b - a > 0.05]


def render(path, out, keep):
    video = has_video(path)
    parts, labels = [], ""
    for i, (a, b) in enumerate(keep):
        if video:
            parts.append(f"[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{i}]")
            labels += f"[v{i}]"
        parts.append(f"[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS[a{i}]")
        labels += f"[a{i}]"
    n = len(keep)
    if video:
        parts.append(f"{labels}concat=n={n}:v=1:a=1[v][a]")
        maps = ["-map", "[v]", "-map", "[a]"]
    else:
        parts.append(f"{labels}concat=n={n}:v=0:a=1[a]")
        maps = ["-map", "[a]"]
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", path,
           "-filter_complex", ";".join(parts), *maps, out]
    r = run(cmd)
    if r.returncode != 0:
        sys.exit(r.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--db", type=float, default=-35)
    ap.add_argument("--min", type=float, default=0.5, dest="min_len")
    ap.add_argument("--pad", type=float, default=0.15)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    silences, total = detect_silence(a.input, a.db, a.min_len)
    keep = keep_segments(silences, total, a.pad)
    kept = sum(b - x for x, b in keep)
    print(json.dumps({"total_sec": round(total, 2), "kept_sec": round(kept, 2),
                      "removed_sec": round(total - kept, 2), "keep": keep},
                     ensure_ascii=False, indent=1))
    if not a.dry_run and keep:
        render(a.input, a.output, keep)


if __name__ == "__main__":
    main()
