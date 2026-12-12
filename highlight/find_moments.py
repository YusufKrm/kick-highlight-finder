import json
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

LAUGH_EMOTE = re.compile(r"kekw|kekle|kekl|lul|omegalul|lmao|icant|xdd|kappa|pepela|hypedeli|ajsj", re.I)
LAUGH_TEXT = re.compile(r"(ha){2,}|(ah){2,}|(sj){2,}|(js){2,}|(sk){2,}|xd+|😂|🤣|💀|ölü|oldum|aglad|ağlad|koptum|bayıl|gülmekten", re.I)
HYPE = re.compile(r"\bw+\b|pog|efsane|helal|nasıl ya|noluyo|ne oluyo|amk|aq|oha+|vay+|clip|klip", re.I)
SMASH = re.compile(r"^[^aeıioöuü\s\[\]]{5,}$", re.I)

CHAT_LAG = 6.0
CLIP_BEFORE = 32.0
CLIP_AFTER = 6.0
MIN_GAP = 90.0


NOISE = re.compile(r"CC-|\bkod|ald[ıi]m|alamad|alam[ıi]yo|almad|giveaway|çekiliş|cekilis|https?://", re.I)


def laugh_score(text: str) -> float:
    emotes = re.findall(r"\[emote:\d+:([^\]]+)\]", text)
    plain = re.sub(r"\[emote:[^\]]+\]", " ", text).strip()
    if NOISE.search(plain):
        return 0.0
    s = 1.0 if any(LAUGH_EMOTE.search(e) for e in emotes) else 0.0
    if LAUGH_TEXT.search(plain):
        s += 1.0
    elif SMASH.match(plain.replace(" ", "")):
        s += 0.5
    if HYPE.search(plain):
        s += 0.3
    return min(s, 1.5)


def rolling_z(x, win):
    k = np.ones(win) / win
    mu = np.convolve(x, k, mode="same")
    var = np.convolve((x - mu) ** 2, k, mode="same")
    return (x - mu) / (np.sqrt(var) + 1e-6)


def smooth(x, win):
    return np.convolve(x, np.ones(win) / win, mode="same")


def main(vod_dir, n=25):
    d = Path(vod_dir)
    info = json.load(open(d / "info.json"))
    T = int(info["duration"]) + 1
    rate, laugh = np.zeros(T), np.zeros(T)
    msgs = [json.loads(l) for l in open(d / "chat.jsonl")]
    seen = set()
    for m in msgs:
        i = int(m["t"])
        if not 0 <= i < T or NOISE.search(m["text"]):
            continue
        rate[i] += 1
        key = (m["user"], i // 5)
        ls = laugh_score(m["text"])
        if ls and key not in seen:
            seen.add(key)
            laugh[i] += ls

    loud = np.full(T, -80.0)
    if (d / "audio16k.wav").exists():
        with sf.SoundFile(d / "audio16k.wav") as f:
            sr = f.samplerate
            for i, block in enumerate(f.blocks(blocksize=sr)):
                if i >= T:
                    break
                loud[i] = 20 * np.log10(np.sqrt(np.mean(block ** 2)) + 1e-9)

    W = 300
    rate_z = rolling_z(smooth(rate, 8), W)
    laugh_z = rolling_z(smooth(laugh, 8), W)
    loud_z = rolling_z(smooth(loud, 3), W)
    loud_shift = np.roll(loud_z, int(CHAT_LAG))
    sl = smooth(laugh, 8)
    ref = np.percentile(sl[sl > 0], 90) if (sl > 0).any() else 1.0
    score = (1.0 * laugh_z + 0.5 * rate_z + 0.35 * np.clip(loud_shift, 0, None)
             + 2.0 * np.log2(1 + sl / ref))
    score[smooth(rate, 8) < 0.3] = 0

    order = np.argsort(score)[::-1]
    picked = []
    for i in order:
        if score[i] <= 1.5 or len(picked) >= n:
            break
        if all(abs(i - p) >= MIN_GAP for p in picked):
            picked.append(int(i))

    cands = []
    for p in sorted(picked):
        event = p - CHAT_LAG
        win = [m for m in msgs if p - 4 <= m["t"] <= p + 12]
        sample = [re.sub(r"\[emote:\d+:([^\]]+)\]", r":\1:", m["text"]) for m in win][:15]
        cands.append({
            "peak": p,
            "start": max(0.0, round(event - CLIP_BEFORE, 1)),
            "end": round(event + CLIP_AFTER, 1),
            "score": round(float(score[p]), 2),
            "chat_per_sec": round(float(smooth(rate, 8)[p]), 1),
            "laugh_per_sec": round(float(smooth(laugh, 8)[p]), 1),
            "chat_sample": sample,
        })
    json.dump(cands, open(d / "candidates.json", "w"), ensure_ascii=False, indent=1)
    np.savez_compressed(d / "signals.npz", rate=rate, laugh=laugh, loud=loud, score=score)
    print(f"{len(msgs)} mesaj, {len(cands)} aday")
    for c in sorted(cands, key=lambda c: -c["score"])[:10]:
        hh = int(c["start"]) // 3600, int(c["start"]) % 3600 // 60, int(c["start"]) % 60
        print(f"{hh[0]}:{hh[1]:02d}:{hh[2]:02d}  skor {c['score']:5.2f}  chat {c['chat_per_sec']}/sn  |  {' / '.join(c['chat_sample'][:4])[:110]}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 25)

