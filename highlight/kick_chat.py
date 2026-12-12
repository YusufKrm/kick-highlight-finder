import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
API = "https://kick.com/api/v2/channels/{cid}/messages?start_time={ts}"
CHUNK = 600
WORKERS = 4


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def fetch(cid, epoch):
    url = API.format(cid=cid, ts=iso(epoch))
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)["data"]
        except Exception as e:
            time.sleep(2 * (attempt + 1))
            err = e
    raise RuntimeError(f"{url}: {err}")


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def worker(cid, start, a, b):
    out, cur = [], a
    while cur < b:
        d = fetch(cid, cur)
        msgs = d.get("messages") or []
        for m in msgs:
            t = parse_ts(m["created_at"])
            if a <= t < b:
                out.append({"t": round(t - start, 2), "id": m["id"],
                            "user": m["sender"]["username"], "text": m["content"]})
        nxt = int(d["cursor"]) / 1e6 if d.get("cursor") else cur + 5
        cur = max(nxt, cur + 1) if msgs else cur + 5
        time.sleep(0.25)
    return out


def main(info_path, out_path):
    info = json.load(open(info_path))
    cid, start, dur = info["channel_id"], info["timestamp"], info["duration"]
    windows = [(start + s, start + min(s + CHUNK, dur)) for s in range(0, int(dur) + 1, CHUNK)]
    done = 0
    allm = {}
    with ThreadPoolExecutor(WORKERS) as ex:
        for res in ex.map(lambda w: worker(cid, start, *w), windows):
            for m in res:
                allm[m["id"]] = m
            done += 1
            print(f"\r{done}/{len(windows)} dilim, {len(allm)} mesaj", end="", flush=True)
    with open(out_path, "w") as f:
        for m in sorted(allm.values(), key=lambda m: m["t"]):
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    print(f"\nkaydedildi: {out_path}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

