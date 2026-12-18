#!/usr/bin/env python3
"""Assemble one vertical episode from an edit file (JSON) with ffmpeg.

The edit file lists the shots (video clips or still images) in order, and the audio
(voice lines, music cues, sound effects) placed on the timeline. The script:

  * scales/crops every shot to 1080x1920 at 30 fps, holds the last frame if a clip is short
  * places every audio file at its start time, with gain and fades
  * lowers the music automatically while someone speaks (ducking)
  * normalises the final mix to -14 LUFS / -1 dBTP
  * renders H.264 + AAC MP4

Usage:
    python3 assemble.py edits/S01E01.json            # render
    python3 assemble.py edits/S01E01.json --check    # only check files and timing
    python3 assemble.py edits/S01E01.json --dry-run  # print the ffmpeg command
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

WIDTH, HEIGHT, FPS = 1080, 1920, 30
SAMPLE_RATE = 48000
TARGET_LUFS, TARGET_TP = -14, -1
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO_TYPES = ("voice", "music", "sfx")
EPISODE_MIN, EPISODE_MAX = 55.0, 62.0


class EditError(ValueError):
    pass


@dataclass
class Shot:
    id: str
    path: Path
    duration: float
    start_in: float = 0.0

    @property
    def is_image(self) -> bool:
        return self.path.suffix.lower() in IMAGE_EXT


@dataclass
class Sound:
    type: str
    id: str
    path: Path
    start: float
    duration: float | None
    start_in: float = 0.0
    gain_db: float = 0.0
    fade_in: float = 0.0
    fade_out: float = 0.0


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def _num(d: dict, key: str, default: float | None = None, where: str = "") -> float | None:
    v = d.get(key, default)
    if v is None:
        return None
    if not isinstance(v, (int, float)) or v < 0:
        raise EditError(f"{where}: '{key}' must be a number >= 0")
    return float(v)


def load_edit(edit_path: Path) -> tuple[dict, list[Shot], list[Sound]]:
    data = json.loads(edit_path.read_text(encoding="utf-8"))
    base = edit_path.parent
    folders = {k: (base / v) for k, v in data.get("folders", {}).items()}

    def resolve(kind: str, name: str) -> Path:
        return (folders.get(kind, base) / name).resolve()

    shots: list[Shot] = []
    for i, s in enumerate(data.get("shots", []), 1):
        where = f"shot #{i}"
        if "file" not in s:
            raise EditError(f"{where}: missing 'file'")
        dur = _num(s, "duration", where=where)
        if not dur:
            raise EditError(f"{where}: 'duration' must be > 0")
        shots.append(Shot(s.get("id", f"SH{i:02}"), resolve("video", s["file"]), dur, _num(s, "in", 0.0, where)))
    if not shots:
        raise EditError("The edit has no shots.")

    sounds: list[Sound] = []
    for i, a in enumerate(data.get("audio", []), 1):
        where = f"audio #{i}"
        if a.get("type") not in AUDIO_TYPES:
            raise EditError(f"{where}: 'type' must be one of {AUDIO_TYPES}")
        if "file" not in a:
            raise EditError(f"{where}: missing 'file'")
        start = _num(a, "start", 0.0, where)
        end = _num(a, "end", None, where)
        if end is not None and end <= start:
            raise EditError(f"{where}: 'end' must be after 'start'")
        gain = a.get("gain_db", 0.0)
        if not isinstance(gain, (int, float)):
            raise EditError(f"{where}: 'gain_db' must be a number")
        sounds.append(Sound(
            type=a["type"], id=a.get("id", Path(a["file"]).stem),
            path=resolve(a["type"], a["file"]), start=start,
            duration=(end - start) if end is not None else None,
            start_in=_num(a, "in", 0.0, where), gain_db=float(gain),
            fade_in=_num(a, "fade_in", 0.0, where), fade_out=_num(a, "fade_out", 0.0, where),
        ))
    return data, shots, sounds


def check(data: dict, shots: list[Shot], sounds: list[Sound]) -> tuple[list[str], list[str]]:
    """Return (errors, warnings)."""
    errors, warnings = [], []
    for s in shots:
        if not s.path.is_file():
            errors.append(f"Missing shot file: {s.id} -> {s.path}")
    for a in sounds:
        if not a.path.is_file():
            errors.append(f"Missing {a.type} file: {a.id} -> {a.path}")
    total = sum(s.duration for s in shots)
    if not EPISODE_MIN <= total <= EPISODE_MAX:
        warnings.append(f"Episode length is {total:.1f}s (target {EPISODE_MIN:.0f}-{EPISODE_MAX:.0f}s)")
    for a in sounds:
        if a.start >= total:
            warnings.append(f"{a.id} starts at {a.start:.1f}s, after the end of the picture ({total:.1f}s)")
    return errors, warnings


def fill_durations(sounds: list[Sound], total: float) -> None:
    for a in sounds:
        if a.duration is None:
            a.duration = max(0.01, probe_duration(a.path) - a.start_in)
        a.duration = min(a.duration, max(0.01, total - a.start))


def build_command(data: dict, shots: list[Shot], sounds: list[Sound], output: Path) -> list[str]:
    total = sum(s.duration for s in shots)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-stats"]
    filters: list[str] = []

    # ---- video
    for s in shots:
        if s.is_image:
            cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{s.duration:.3f}", "-i", str(s.path)]
        else:
            cmd += ["-ss", f"{s.start_in:.3f}", "-t", f"{s.duration:.3f}", "-i", str(s.path)]
    for i, s in enumerate(shots):
        filters.append(
            f"[{i}:v]fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},setsar=1,format=yuv420p,"
            f"tpad=stop_mode=clone:stop_duration={s.duration:.3f},"
            f"trim=duration={s.duration:.3f},setpts=PTS-STARTPTS[v{i}]"
        )
    filters.append("".join(f"[v{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=0[vout]")

    # ---- audio
    n_in = len(shots)
    buses: dict[str, list[str]] = {t: [] for t in AUDIO_TYPES}
    for k, a in enumerate(sounds):
        idx = n_in + k
        cmd += ["-i", str(a.path)]
        chain = [
            f"aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo",
            f"atrim=start={a.start_in:.3f}:duration={a.duration:.3f}",
            "asetpts=PTS-STARTPTS",
            f"volume={a.gain_db}dB",
        ]
        if a.fade_in:
            chain.append(f"afade=t=in:st=0:d={min(a.fade_in, a.duration):.3f}")
        if a.fade_out:
            fo = min(a.fade_out, a.duration)
            chain.append(f"afade=t=out:st={a.duration - fo:.3f}:d={fo:.3f}")
        delay = int(round(a.start * 1000))
        chain.append(f"adelay={delay}:all=1")
        label = f"a{k}"
        filters.append(f"[{idx}:a]" + ",".join(chain) + f"[{label}]")
        buses[a.type].append(label)

    def mix(labels: list[str], out: str) -> str | None:
        if not labels:
            return None
        if len(labels) == 1:
            filters.append(f"[{labels[0]}]anull[{out}]")
        else:
            filters.append("".join(f"[{l}]" for l in labels) +
                           f"amix=inputs={len(labels)}:duration=longest:normalize=0[{out}]")
        return out

    voice = mix(buses["voice"], "voicebus")
    music = mix(buses["music"], "musicbus")
    sfx = mix(buses["sfx"], "sfxbus")

    duck = data.get("ducking", {"enabled": True})
    if voice and music and duck.get("enabled", True):
        filters.append(f"[{voice}]asplit=2[voicemix][voicekey]")
        filters.append(
            f"[{music}][voicekey]sidechaincompress=threshold={duck.get('threshold', 0.02)}:"
            f"ratio={duck.get('ratio', 8)}:attack={duck.get('attack_ms', 20)}:"
            f"release={duck.get('release_ms', 400)}[musicducked]"
        )
        voice, music = "voicemix", "musicducked"

    final_buses = [b for b in (voice, music, sfx) if b]
    if final_buses:
        if len(final_buses) == 1:
            filters.append(f"[{final_buses[0]}]anull[mix]")
        else:
            filters.append("".join(f"[{b}]" for b in final_buses) +
                           f"amix=inputs={len(final_buses)}:duration=longest:normalize=0[mix]")
        filters.append(
            f"[mix]apad=whole_dur={total:.3f},atrim=duration={total:.3f},"
            f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA=11,"
            f"aresample={SAMPLE_RATE},aformat=sample_rates={SAMPLE_RATE}:channel_layouts=stereo[aout]"
        )
    else:
        filters.append(f"anullsrc=r={SAMPLE_RATE}:cl=stereo,atrim=duration={total:.3f}[aout]")

    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ar", str(SAMPLE_RATE),
        "-movflags", "+faststart", "-t", f"{total:.3f}",
        str(output),
    ]
    return cmd


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Render a 9:16 episode from an edit file.")
    p.add_argument("edit", type=Path, help="Edit file, e.g. edits/S01E01.json")
    p.add_argument("-o", "--output", type=Path, help="Output MP4 (default: from the edit file, or renders/<episode>.mp4)")
    p.add_argument("--check", action="store_true", help="Only check files and timing")
    p.add_argument("--dry-run", action="store_true", help="Print the ffmpeg command instead of running it")
    a = p.parse_args(argv)

    try:
        data, shots, sounds = load_edit(a.edit)
    except (EditError, json.JSONDecodeError, OSError) as e:
        print(f"Error in {a.edit}: {e}", file=sys.stderr)
        return 1

    errors, warnings = check(data, shots, sounds)
    total = sum(s.duration for s in shots)
    print(f"{data.get('episode', a.edit.stem)}: {len(shots)} shots, {len(sounds)} sounds, {total:.1f}s")
    for w in warnings:
        print(f"  warning: {w}")
    for e in errors:
        print(f"  error: {e}")
    if errors:
        return 1
    if a.check:
        print("  OK")
        return 0

    output = a.output or (a.edit.parent / data["output"] if "output" in data
                          else Path("renders") / f"{data.get('episode', a.edit.stem)}.mp4")
    output = output.resolve()
    fill_durations(sounds, total)
    cmd = build_command(data, shots, sounds, output)
    if a.dry_run:
        print(shlex.join(cmd))
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(cmd)
    if result.returncode != 0:
        print("ffmpeg failed.", file=sys.stderr)
        return result.returncode
    print(f"Rendered {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
