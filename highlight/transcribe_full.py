import json
import sys
from pathlib import Path

import mlx_whisper
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_clip  # noqa: E402
import transcribe_cands as tc  # noqa: E402

CHUNK = 600.0
MODEL = "mlx-community/whisper-large-v3-turbo"


def main(vod_dir):
    d = Path(vod_dir)
    out = d / "transcript_full.json"
    segs = json.load(open(out)) if out.exists() else []
    done_until = max((s["e"] for s in segs), default=0.0)
    done_until = (done_until // CHUNK) * CHUNK if segs else 0.0
    segs = [s for s in segs if s["s"] < done_until]
    wav = d / "audio16k.wav"
    info = json.load(open(d / "info.json"))
    if not wav.exists():
        info = render_clip.ensure_formats(d, info)
    total = info.get("duration") or sf.info(wav).duration
    a = done_until
    while a < total:
        b = min(a + CHUNK, total)
        if wav.exists():
            with sf.SoundFile(wav) as f:
                f.seek(int(a * f.samplerate))
                audio = f.read(int((b - a) * f.samplerate), dtype="float32")
        else:
            audio = tc.stream_audio(info, a, b)
        r = mlx_whisper.transcribe(audio, path_or_hf_repo=MODEL, language="tr",
                                   condition_on_previous_text=False)
        for s in r["segments"]:
            t = s["text"].strip()
            if t:
                segs.append({"s": round(a + s["start"], 2), "e": round(a + s["end"], 2), "text": t})
        json.dump(segs, open(out, "w"), ensure_ascii=False)
        print(f"{d.name}: {b / 60:.0f}/{total / 60:.0f} dk", flush=True)
        a = b


if __name__ == "__main__":
    for x in sys.argv[1:]:
        main(x)

