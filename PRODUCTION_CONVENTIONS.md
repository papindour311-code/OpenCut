# The Chronicles of Aetheria — Production Conventions

Shared by all six production repositories. Same file in each repo: change it everywhere or nowhere.

## The pipeline

| Repo | Role | Produces |
|---|---|---|
| **artcraft** | Story canon + image/video prompts | Series bible, character LOCK prompts, location prompts, per-episode shot prompts |
| **voicestudio** | Voices and dialogue | Voice casting, pronunciation guide, per-episode dialogue scripts, voice files |
| **opentune** | Music | Musical direction, leitmotifs, music generation prompts, cue sheets |
| **sfx-kit** | Sound effects | SFX catalog with IDs, SFX generation prompts, ambiences |
| **openverse-api** | Free media sourcing | Search tool for openly licensed audio/images on Openverse, with automatic credits |
| **opencut** | Editing and export | Edit decision files and an `ffmpeg` assembly script that renders the final 9:16 episode |

Flow for one episode:

```
artcraft (script + shot prompts) ──► generate video clips
voicestudio (dialogue)          ──► generate voice lines
opentune (cue sheet)            ──► generate music
sfx-kit (SFX list)              ──► generate / pick SFX
openverse-api                   ──► fill gaps with openly licensed media + credits
                                        │
                                        ▼
                     opencut (edit file) ──► final S01E01.mp4
```

## IDs

| Thing | Format | Example |
|---|---|---|
| Episode | `S{season:02}E{episode:02}` | `S01E01` |
| Shot | `{episode}_SH{shot:02}` | `S01E01_SH03` |
| Dialogue line | `{episode}_L{line:02}_{CHARACTER}` | `S01E01_L04_KAEL` |
| Music cue | `{episode}_M{cue:02}` | `S01E01_M01` |
| SFX (catalog) | `{FAMILY}_{NAME}_{variant:02}` | `MAG_AETHER_SENSE_01` |

Episode numbering is absolute within a season: Season 2 starts at `S02E01` (= episode 41 of the series).

Character codes: `KAEL`, `NYX`, `LYRA`, `ELIA`, `DARIUS`, `MORDRAK`, `IGNOR`, `CRYOS`, `VESPERA`, `SKARN`, `TORVIN`, `ALDRIC`, `MAREN`, `ANCIENT_DRAGON`, `VILLAGER1`, `VILLAGER2`, `VILLAGER3`, `NARRATOR`.

## Technical specs

| Asset | Spec |
|---|---|
| Video clips | 1080×1920 (9:16), 30 fps, H.264 MP4 |
| Voice lines | WAV, 48 kHz, mono, 24-bit, no music or reverb baked in |
| Music | WAV, 48 kHz, stereo |
| SFX | WAV, 48 kHz, mono or stereo |
| Final episode | 1080×1920, 30 fps, H.264 + AAC 192 kbps, loudness −14 LUFS integrated, true peak −1 dBTP |
| Episode length | 55–62 s |

## Episode beats (from the bible)

| Beat | Time |
|---|---|
| Hook | 0–5 s |
| Discovery | 5–20 s |
| Action | 20–45 s |
| Twist | 45–55 s |
| Cliffhanger | 55–60 s |

## Rules

- **No text, no logos** inside generated images or video. Titles and subtitles are added in the edit only.
- **Canon wins.** If a prompt or script contradicts `artcraft/canon/`, the canon is right and the prompt is fixed.
- **Every third-party asset gets a credit line** (see `openverse-api`). No asset without a known license.
