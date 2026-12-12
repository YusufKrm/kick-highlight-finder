import json
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path

import mlx_whisper
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_clip  # noqa: E402

MODEL = "mlx-community/whisper-large-v3-turbo"
PAD_BEFORE, PAD_AFTER = 20.0, 10.0


def stream_audio(info, a, b, sr=16000):
    f = min(info["formats"], key=lambda f: f.get("tbr") or 1e9)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}",
                        "-i", f["url"], "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.float32)


def main(vod_dir, top=12):
    d = Path(vod_dir)
    cands = json.load(open(d / "candidates.json"))
    cands = sorted(cands, key=lambda c: -c["score"])[:top]
    wav = d / "audio16k.wav"
    info = None if wav.exists() else render_clip.ensure_formats(d, json.load(open(d / "info.json")))
    txp = d / "candidates_tx.json"
    done = json.load(open(txp)) if txp.exists() else []
    cands = [c for c in cands if not any(abs(c["peak"] - x["peak"]) < 30 for x in done)]
    with (sf.SoundFile(wav) if wav.exists() else nullcontext()) as f:
        for i, c in enumerate(cands):
            a = max(0.0, c["start"] - PAD_BEFORE)
            b = c["end"] + PAD_AFTER
            if f is not None:
                f.seek(int(a * f.samplerate))
                audio = f.read(int((b - a) * f.samplerate), dtype="float32")
            else:
                audio = stream_audio(info, a, b)
            r = mlx_whisper.transcribe(audio, path_or_hf_repo=MODEL, language="tr",
                                       word_timestamps=True, condition_on_previous_text=False)
            words = []
            for seg in r["segments"]:
                for w in seg.get("words", []):
                    words.append({"w": w["word"].strip(), "s": round(a + w["start"], 2),
                                  "e": round(a + w["end"], 2)})
            c["tx_window"] = [a, b]
            c["words"] = words
            c["text"] = " ".join(w["w"] for w in words)
            print(f"[{i+1}/{len(cands)}] {int(c['start'])}s: {c['text'][:140]}", flush=True)
            done.append(c)
            json.dump(done, open(txp, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12)

