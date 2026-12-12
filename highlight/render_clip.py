import json
import subprocess
import sys
from pathlib import Path

W, H = 1080, 1920
FG_Y = 600
FONT_DIR = "/System/Library/Fonts/Supplemental"
FONT = "Arial Black"
ZOOM = 0.14


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def ass_time(t: float) -> str:
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    return f"{h}:{m:02d}:{t % 60:05.2f}"


def chunk_words(words, max_words=3, gap=0.45):
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w["s"] - cur[-1]["e"] > gap
                    or cur[-1]["w"][-1:] in ".?!,"):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


def build_ass(words, title, dur, path, res=(W, H), sub_y=None, sub_size=86):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {res[0]}
PlayResY: {res[1]}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{FONT},{sub_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,7,3,5,60,60,0,1
Style: Title,{FONT},64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,6,0,5,70,70,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    if title:
        ev.append(f"Dialogue: 1,{ass_time(0)},{ass_time(dur)},Title,,0,0,0,,{{\\pos(540,330)}}{tr_upper(title)}")
    cx = res[0] // 2
    sub_y = sub_y or FG_Y + 608 + 190
    chunks = chunk_words(words)
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else ch[-1]["e"] + 0.6
        for wi, w in enumerate(ch):
            s = w["s"]
            e = ch[wi + 1]["s"] if wi + 1 < len(ch) else min(nxt, ch[-1]["e"] + 0.6)
            if e <= 0 or s >= dur:
                continue
            parts = []
            for wj, x in enumerate(ch):
                t = tr_upper(x["w"])
                parts.append("{\\c&H00E5FF&\\fscx112\\fscy112}" + t + "{\\c&HFFFFFF&\\fscx100\\fscy100}"
                             if wj == wi else t)
            ev.append(f"Dialogue: 0,{ass_time(s)},{ass_time(min(e, dur))},Sub,,0,0,0,,{{\\pos({cx},{sub_y})}}" + " ".join(parts))
    Path(path).write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def build_bit_ass(caption, dur, path, pos="top"):
    y = 30 if pos == "top" else 690
    align = 8 if pos == "top" else 2
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Helvetica Neue,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2.6,0,{align},80,80,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = f"Dialogue: 0,{ass_time(0)},{ass_time(dur)},Cap,,0,0,0,,{{\\pos(640,{y})}}{caption}\n"
    Path(path).write_text(head + ev, encoding="utf-8")


def ensure_formats(vod_dir, info):
    if "formats" in info:
        return info
    r = subprocess.run(["yt-dlp", "--no-warnings", "-J", info["webpage_url"]], capture_output=True, text=True, check=True)
    full = json.loads(r.stdout)
    info = {**full, **{k: v for k, v in info.items() if k not in full}}
    json.dump(info, open(Path(vod_dir) / "info.json", "w"), ensure_ascii=False)
    return info


def stream_url(info):
    fmts = {f["format_id"]: f for f in info["formats"]}
    f = fmts.get("1080p60") or max(info["formats"], key=lambda f: f.get("height") or 0)
    return f["url"], f.get("http_headers", {})


def render(vod_dir, clip, words_all, info):
    d = Path(vod_dir)
    info = ensure_formats(vod_dir, info)
    out_dir = d / "clips"
    out_dir.mkdir(exist_ok=True)
    a, b = float(clip["start"]), float(clip["end"])
    dur = b - a
    words = [{"w": w["w"], "s": w["s"] - a, "e": w["e"] - a}
             for w in words_all if w["e"] > a and w["s"] < b]
    ass = out_dir / f"{clip['id']}.ass"
    yatay = clip.get("format") == "yatay"
    bit = clip.get("format") == "bit"
    if bit:
        build_bit_ass(clip.get("caption", ""), dur, ass, clip.get("caption_pos", "top"))
    elif yatay:
        build_ass(words, "", dur, ass, res=(1920, 1080), sub_y=960, sub_size=78)
    else:
        build_ass(words, clip.get("title", ""), dur, ass)

    p = float(clip["punch"]) - a if clip.get("punch") is not None else -100
    z = f"(1+{ZOOM}*clip((t-{p:.2f})/0.12,0,1)*clip(({p:.2f}+1.6-t)/0.25,0,1))"
    url, headers = stream_url(info)
    hdr = "".join(f"{k}: {v}\r\n" for k, v in headers.items())
    fg_h = 608
    audio = f"[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=in:d=0.08,afade=t=out:st={dur - 0.3:.2f}:d=0.3[au]"
    if bit:
        graph = (
            f"[0:v]scale=w='trunc(1280*{z}/2)*2':h=-2:eval=frame,crop=1280:720:(iw-1280)/2:(ih-720)/2,"
            f"ass='{ass}':fontsdir=/System/Library/Fonts,format=yuv420p[v];" + audio
        )
    elif yatay:
        graph = (
            f"[0:v]scale=w='trunc(1920*{z}/2)*2':h=-2:eval=frame,crop=1920:1080:(iw-1920)/2:(ih-1080)/2,"
            f"ass='{ass}':fontsdir={FONT_DIR},format=yuv420p[v];" + audio
        )
    else:
        graph = (
            f"[0:v]split[a][b];"
            f"[a]scale=-2:{H},crop={W}:{H},boxblur=25:2,eq=brightness=-0.18:saturation=1.2[bg];"
            f"[b]scale=w='trunc({W}*{z}/2)*2':h=-2:eval=frame,"
            f"crop={W}:{fg_h}:(iw-{W})/2:(ih-{fg_h})/2[fg];"
            f"[bg][fg]overlay=0:{FG_Y}:shortest=1,"
            f"ass='{ass}':fontsdir={FONT_DIR},format=yuv420p[v];" + audio
        )
    out = out_dir / f"{clip['id']}.mp4"
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    if hdr:
        cmd += ["-headers", hdr]
    cmd += ["-ss", f"{a:.2f}", "-t", f"{dur:.2f}", "-i", url,
            "-filter_complex", graph, "-map", "[v]", "-map", "[au]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", "60",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)
    return out


def main(vod_dir, clips_path):
    d = Path(vod_dir)
    info = json.load(open(d / "info.json"))
    words_all = []
    for tx in sorted(d.glob("candidates_tx*.json")):
        for c in json.load(open(tx)):
            words_all += c.get("words", [])
    words_all.sort(key=lambda w: w["s"])
    dedup = []
    for w in words_all:
        if not dedup or w["s"] >= dedup[-1]["e"] - 0.05:
            dedup.append(w)
    for clip in json.load(open(clips_path)):
        out = render(vod_dir, clip, dedup, info)
        print("hazir:", out, flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

