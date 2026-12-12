import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storylines import norm  # noqa: E402

HASSAS = re.compile(r"deprem|enkaz|baz istasyon|arama kurtarma|kurtarma ekib|hayatını kaybet|öldü|ölü |cenaze|"
                    r"şehit|yaralı|afet|kayıp|patlama|saldırı|savaş", re.I)


def main(data_dir, terms):
    data = Path(data_dir)
    for vd in sorted(data.glob("*")):
        if not (vd / "chat.jsonl").exists():
            continue
        msgs = [json.loads(l) for l in open(vd / "chat.jsonl")]
        T = int(max(m["t"] for m in msgs)) + 2
        cpath = vd / "candidates.json"
        cands = json.load(open(cpath)) if cpath.exists() else []
        def hassas(t):
            win = [m["text"] for m in msgs if t - 120 <= m["t"] <= t + 60]
            return sum(bool(HASSAS.search(x)) for x in win) >= 3
        before = len(cands)
        cands = [c for c in cands if not hassas(c["peak"])]
        removed = before - len(cands)
        for term in terms:
            series = np.zeros(T)
            seen = set()
            for m in msgs:
                if term in " ".join(norm(m["text"])) and (m["user"], int(m["t"]) // 20) not in seen:
                    seen.add((m["user"], int(m["t"]) // 20))
                    series[int(m["t"])] += 1
            sm = np.convolve(series, np.ones(20), mode="same")
            if sm.max() < 6:
                continue
            p = int(sm.argmax())
            if hassas(p) or any(abs(c["peak"] - p) < 60 for c in cands):
                continue
            sample = [re.sub(r"\[emote:\d+:([^\]]+)\]", r":\1:", m["text"]) for m in msgs if p - 15 <= m["t"] <= p + 10][:15]
            cands.append({"peak": p, "start": max(0.0, p - 45.0), "end": p - 2.0, "score": 99.0,
                          "story": term, "chat_per_sec": round(float(sm[p]) / 20, 1), "laugh_per_sec": 0,
                          "chat_sample": sample})
        json.dump(cands, open(cpath, "w"), ensure_ascii=False, indent=1)
        print(f"{vd.name}: {len(cands)} aday ({removed} hassas aday çıkarıldı), hikaye: "
              + ", ".join(f"{c['story']}@{c['peak'] // 60}dk" for c in cands if c.get("story")))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])

