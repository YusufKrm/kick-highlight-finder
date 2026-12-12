import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

WIN = 600
STOP = set("""
abi aga ama ben bir biz bu bunu buna da de daha diye en gibi hadi her için ile işte kadar kanka ki
mi mı mu mü ne neden niye o olan oldu olur sen siz şu şey ve var ya yok çok az iyi güzel aynen evet
hayır tamam abim knk kanka bence sanki bile şimdi sonra önce artık gel git yap ver bak dedi diyor
napıyon naber selam merhaba iyi akşamlar hayırlı helal sağol teşekkürler abi abii abiii
olsun olm oğlum lan amk aq mk ananı yayın yayını yayında chat chatte yorum oyun oyunu oyunda
bunlar onlar şunu onu bana sana ona bizi sizi beni seni kim nasıl nerde nerede zaman sadece bütün
hep hiç hala daha zaten tam bari belki galiba acaba falan filan böyle öyle şöyle burada orada şurada
geliyor gidiyor oluyor yapıyor biliyor istiyor oldu olmuş olacak yapma yapın bakın bakalım
""".split())
TOKEN = re.compile(r"[a-zçğıöşü0-9]{4,}")


def norm(text):
    t = re.sub(r"\[emote:\d+:[^\]]+\]", " ", text)
    t = re.sub(r"@\S+|https?://\S+", " ", t)
    t = t.replace("I", "ı").replace("İ", "i").lower()
    t = re.sub(r"(.)\1{2,}", r"\1", t)
    return [w for w in TOKEN.findall(t) if w not in STOP and not re.fullmatch(r"[^aeıioöuü]+", w)]


def main(data_dir, out_path=None):
    streams = {}
    for f in sorted(Path(data_dir).glob("*/chat.jsonl")):
        name = f.parent.name
        info = json.load(open(f.parent / "info.json"))
        wins = defaultdict(Counter)
        users = defaultdict(lambda: defaultdict(set))
        samples = defaultdict(list)
        for line in open(f):
            m = json.loads(line)
            w = int(m["t"] // WIN)
            toks = norm(m["text"])
            grams = set(toks) | {f"{a} {b}" for a, b in zip(toks, toks[1:])}
            for g in grams:
                wins[w][g] += 1
                users[w][g].add(m["user"])
                if len(samples[g]) < 400:
                    samples[g].append((m["t"], m["text"][:90]))
        streams[name] = (info, wins, users, samples)

    allwins = [w for _, wins, _, _ in streams.values() for w in wins.values()]
    common = Counter()
    for w in allwins:
        common.update(t for t, c in w.items() if c >= 3)
    generic = {t for t, c in common.items() if c > 0.2 * len(allwins)}

    bursts = defaultdict(list)
    for name, (info, wins, users, samples) in streams.items():
        total = Counter()
        for w in wins.values():
            total.update(w)
        nwin = max(1, len(wins))
        for term, cnt in total.items():
            if cnt < 15 or term in generic:
                continue
            mean = cnt / nwin
            best = max(wins, key=lambda w: wins[w][term])
            uu = len(users[best][term])
            ratio = wins[best][term] / (mean + 1)
            if uu >= 8 and ratio >= 3:
                bursts[term].append((name, best, uu, round(ratio, 1)))

    stories = []
    for term, bl in bursts.items():
        if len({b[0] for b in bl}) >= 2:
            score = sum(math.log1p(b[2]) for b in bl) * len(bl)
            stories.append({"term": term, "score": round(score, 1),
                            "streams": [{"vod": s, "dakika": w * WIN // 60, "kisi": u, "kat": r} for s, w, u, r in sorted(bl)],
                            "ornek": [txt for s, w, u, r in sorted(bl)[:3]
                                      for t, txt in streams[s][3][term] if w * WIN <= t < (w + 1) * WIN][:9]})
    stories.sort(key=lambda s: -s["score"])
    single = sorted(((t, b[0]) for t, b in bursts.items() if len(b) == 1),
                    key=lambda x: -x[1][2])[:40]
    out = {"suregelen": stories[:60],
           "tek_yayin": [{"term": t, "vod": b[0], "dakika": b[1] * WIN // 60, "kisi": b[2]} for t, b in single]}
    json.dump(out, open(out_path or Path(data_dir) / "storylines.json", "w"), ensure_ascii=False, indent=1)
    for s in stories[:30]:
        print(f"{s['score']:6.1f}  {s['term']:<24} " + " | ".join(f"{x['vod'][5:]} {x['dakika']}dk {x['kisi']}kişi" for x in s["streams"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)

