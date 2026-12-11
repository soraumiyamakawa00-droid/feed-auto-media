#!/usr/bin/env python3
"""フィラー（えー、あのー等）カット: 単語ごとの時刻つき文字起こしJSONを読んで切る。

文字起こしJSONの形（faster-whisper / WhisperX の word_timestamps を簡略化したもの）:
  [{"word": "えー", "start": 1.20, "end": 1.65}, ...]

使い方:
  python3 filler_cut.py 入力.mp4 words.json 出力.mp4 [--extra 語1,語2] [--pad 0.05] [--dry-run]

--dry-run で切る箇所（時刻と語）だけ確認できる。最初は必ず目視確認してから書き出すこと。
"""
import argparse
import json
import re
import sys

from silence_cut import duration, render

# 日本語の基本フィラー。「その」「この」など意味のある語と紛れやすいものは入れない。
FILLERS = ["えー", "えーと", "えーっと", "えっと", "あのー", "あー", "うーん",
           "うん", "んー", "まあ", "なんか", "そのー", "ええと"]


def normalize(w):
    return re.sub(r"[、。,.\s！？!?]", "", w)


def find_cuts(words, fillers, pad):
    cuts = []
    for w in words:
        if normalize(w["word"]) in fillers:
            cuts.append((max(0.0, w["start"] - pad), w["end"] + pad, w["word"]))
    return cuts


def keep_from_cuts(cuts, total):
    keep, cur = [], 0.0
    for s, e, _ in sorted(cuts):
        if s > cur:
            keep.append((cur, s))
        cur = max(cur, e)
    if cur < total:
        keep.append((cur, total))
    return [(round(a, 3), round(b, 3)) for a, b in keep if b - a > 0.05]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("words_json")
    ap.add_argument("output")
    ap.add_argument("--extra", default="", help="追加で切る語（カンマ区切り）")
    ap.add_argument("--pad", type=float, default=0.05)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    words = json.load(open(a.words_json, encoding="utf-8"))
    fillers = set(FILLERS) | {x for x in a.extra.split(",") if x}
    cuts = find_cuts(words, fillers, a.pad)
    total = duration(a.input)
    keep = keep_from_cuts(cuts, total)

    for s, e, w in cuts:
        print(f"CUT {s:7.2f}-{e:7.2f}  {w}")
    print(f"切る箇所 {len(cuts)} 件／{sum(e - s for s, e, _ in cuts):.1f} 秒")
    if not a.dry_run and cuts:
        render(a.input, a.output, keep)
    elif not cuts:
        sys.exit("切る語が見つかりませんでした（Whisperがフィラーを省略している可能性あり）")


if __name__ == "__main__":
    main()
