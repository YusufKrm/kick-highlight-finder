# kick-highlight-finder

Finds the funny moments in long Kick streams using the chat, then cuts them into vertical clips with Turkish subtitles.

A few hours of stream is 20-70k chat messages. Chat already reacts when something funny happens, so I score every second of the stream from chat and audio and look at the top candidates instead of watching the whole VOD.

## How it works

1. `kick_chat.py` downloads the full chat replay from Kick's API (10 minute slices, 4 threads).
2. `find_moments.py` builds three per-second signals: laugh messages (KEKW, "hahaha", "sjsjsj", 😂 ...), messages per second and audio loudness. Each one is turned into a z-score against the surrounding 5 minutes, so quiet and busy parts of the stream are judged separately.
3. Candidates are the top peaks, at least 90 s apart. Each clip window is 32 s before the peak and 6 s after.
4. `transcribe_cands.py` transcribes around the candidates with Whisper (word timestamps).
5. `render_clip.py` cuts only the needed range from the 1080p60 HLS stream with ffmpeg (no full VOD download) and burns in the subtitles.

Score:

```
score = laugh_z + 0.5 * rate_z + 0.35 * max(loud_z, 0) + 2 * log2(1 + laugh / laugh_p90)
```

The last term is there because z-scores alone make small bumps in a quiet section look as big as real laughter. Audio is shifted 6 s because chat reacts a few seconds after the event. Giveaway/code spam is filtered and the same user is counted once per 5 s.

`storylines.py` + `story_cands.py` look for running jokes across several streams: words that suddenly spike in chat (8+ different users, 3x the normal rate, in at least 2 streams).

## Usage

Needs Python 3.12, ffmpeg (with libass) and yt-dlp.

```bash
pip install -r requirements.txt
mkdir -p data/my_vod
yt-dlp -J <kick vod url> > data/my_vod/info.json
python highlight/kick_chat.py data/my_vod/info.json data/my_vod/chat.jsonl
python highlight/find_moments.py data/my_vod 30
python highlight/transcribe_cands.py data/my_vod 15
python highlight/render_clip.py data/my_vod clips.json
```

`clips.json`:

```json
[{"id": "01", "start": 8091.0, "end": 8129.0, "title": "clip title", "punch": 8122.0}]
```

## Notes

- Transcription uses `mlx-whisper` (Apple Silicon). On Windows/Linux swap it for `faster-whisper`.
- Laugh detection is tuned for Turkish chat and Kick emotes.
- It only ranks candidates, I still pick the clips myself.
