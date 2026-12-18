# OpenCut — The Chronicles of Aetheria

Editing and export for the AI anime series **The Chronicles of Aetheria**. One JSON **edit file** per episode describes the cut; `assemble.py` renders the final vertical MP4 with ffmpeg. Pipeline, IDs and specs: [`PRODUCTION_CONVENTIONS.md`](PRODUCTION_CONVENTIONS.md).

## Requirements

- Python 3.9+
- ffmpeg 5+ with libx264 (`ffmpeg -version`)

## Folder layout

```
opencut/
├── assemble.py
├── edits/
│   ├── TEMPLATE.json      ← copy to S01E01.json, etc.
│   └── S01E01.json
├── media/                 ← not in git (large files)
│   ├── video/   S01E01_SH01.mp4 …        (from artcraft prompts)
│   ├── voice/   S01E01_L01_KAEL.wav …    (from voicestudio)
│   ├── music/   S01E01_M01.wav, cliffhanger_sting.wav … (from opentune)
│   └── sfx/     MAG_AETHER_SENSE_01.wav … (from sfx-kit / openverse-api)
└── renders/               ← not in git
    └── S01E01.mp4
```

## Usage

```bash
cp edits/TEMPLATE.json edits/S01E01.json      # then edit it
python3 assemble.py edits/S01E01.json --check # are all files there? is the length right?
python3 assemble.py edits/S01E01.json         # render renders/S01E01.mp4
```

`--dry-run` prints the ffmpeg command instead of running it.

## The edit file

```json
{
  "episode": "S01E01",
  "output": "../renders/S01E01.mp4",
  "folders": { "video": "../media/video", "voice": "../media/voice",
               "music": "../media/music", "sfx": "../media/sfx" },
  "shots": [
    { "id": "S01E01_SH01", "file": "S01E01_SH01.mp4", "duration": 5.0 },
    { "id": "S01E01_SH02", "file": "S01E01_SH02.png", "duration": 4.0 }
  ],
  "audio": [
    { "type": "music", "file": "S01E01_M01.wav", "start": 0, "end": 20, "gain_db": -6, "fade_out": 1.5 },
    { "type": "voice", "id": "S01E01_L01_KAEL", "file": "S01E01_L01_KAEL.wav", "start": 1.0 },
    { "type": "sfx", "file": "MAG_AETHER_SENSE_01.wav", "start": 12.5, "gain_db": -3 }
  ]
}
```

**Shots** play one after the other, in order.

| Field | Meaning |
|---|---|
| `file` | Video clip **or still image** (`.png`, `.jpg`, `.webp`) — images let you cut an animatic from storyboards before any video exists |
| `duration` | Seconds on screen. A clip shorter than this holds its last frame |
| `in` | Optional: start this many seconds into the clip |

Every shot is scaled and cropped to fill 1080×1920 at 30 fps, so generate clips in 9:16 to avoid losing the sides.

**Audio** is placed on the timeline.

| Field | Meaning |
|---|---|
| `type` | `voice`, `music` or `sfx` (put ambiences under `sfx`) |
| `start` | Timeline position in seconds |
| `end` | Optional: cut at this timeline time (default: full file) |
| `in` | Optional: start this many seconds into the file |
| `gain_db` | Volume change, e.g. `-6` |
| `fade_in`, `fade_out` | Fades in seconds |

**Ducking** (on by default): music is automatically lowered while a voice line plays. Tune it with `"ducking": {"threshold": 0.02, "ratio": 8, "attack_ms": 20, "release_ms": 400}` or turn it off with `"ducking": {"enabled": false}`.

## Output

1080×1920, 30 fps, H.264 (CRF 18) + AAC 192 kbps 48 kHz, loudness normalised to −14 LUFS / −1 dBTP (single-pass loudnorm: good for social platforms; for a strict master, measure afterwards).

## Editing guide

**Timing per beat** (from the bible):

| Beat | Time | Typical shots |
|---|---|---|
| Hook | 0–5 s | 1 strong moving shot, sound from frame 1 |
| Discovery | 5–20 s | 2–3 shots |
| Action | 20–45 s | 4–5 shorter shots (3–6 s) |
| Twist | 45–55 s | 1–2 shots + `UI_RISER_01` |
| Cliffhanger | 55–60 s | 1 shot, hard cut on `cliffhanger_sting.wav` + `UI_HIT_01` |

**Rules**
- First frame must already be interesting: no fade from black.
- Last frame = the cliffhanger image. End on the sting, then cut to black (no lingering).
- Keep faces and key action in the upper-middle third; the bottom ~20 % is covered by the app interface.
- Titles and subtitles are added here (or in the platform), never generated in the images.
- Audio levels as a starting point: dialogue 0 dB, music −6 dB (ducked under voice), SFX −3 to −6 dB, ambience −12 to −16 dB.

## Tests

```bash
python3 -m unittest -v test_assemble
```

Builds small dummy clips and sounds with ffmpeg, renders them, and checks size, frame rate, audio format and duration.
