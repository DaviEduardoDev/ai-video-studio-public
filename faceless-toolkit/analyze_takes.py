import json

from pathlib import Path

with open(Path(__file__).resolve().parent / "recordings/ocarina_of_time_64/transcript_analysis.json") as f:
    data = json.load(f)

for fname, item in data.items():
    dur = item["duration"]
    print("=" * 60)
    print(f"FILE: {fname} (Dur: {dur}s)")
    for seg in item["segments"]:
        s0, s1 = seg["start"], seg["end"]
        print(f"--- Seg {s0}s -> {s1}s ---")
        w_strs = []
        for w in seg["words"]:
            word = w["word"]
            st = w["start"]
            en = w["end"]
            w_strs.append(f"{word}({st}-{en})")
        print(" ".join(w_strs))
