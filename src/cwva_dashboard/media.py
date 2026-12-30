"""Reading facts out of media files — trusted-orchestrator only.

``schema:duration`` is a fact about the file, not something a person should have
to remember, so it is read from the video itself with ``ffprobe``.

**This cannot be a registry tool.** It shells out, and the confined worker has
no exec (law 2) — so like ingest and the promotion tail it lives in the trusted
layer, and the route passes the answer to the record tool as an ordinary
argument. The tool stays pure and the agent gains no exec by the back door.

**ffprobe is optional, never required.** A CE install without ffmpeg simply gets
the manual field, so absence degrades to typing rather than to failure. Every
error path returns ``None`` for the same reason: a probe that cannot answer must
not block an entry.
"""

from __future__ import annotations

import json
import shutil
import subprocess

__all__ = ["ffprobe_available", "probe_duration", "iso8601_duration",
           "ffmpeg_available", "reduce_video", "VIDEO_REDUCTIONS"]

_TIMEOUT_S = 20


def ffprobe_available() -> bool:
    return shutil.which("ffprobe") is not None


def iso8601_duration(seconds: float) -> str:
    """Seconds -> an ``xsd:duration`` literal such as ``PT1H2M34S``.

    Whole seconds: the existing record uses ``PT34S``, and sub-second precision
    on a gallery video is noise. Rounds rather than truncates so a 33.7s clip
    does not become 33.
    """
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    out = "PT"
    if hours:
        out += f"{hours}H"
    if minutes:
        out += f"{minutes}M"
    if secs or out == "PT":
        out += f"{secs}S"
    return out


def probe_duration(path) -> str | None:
    """The clip's duration as an ``xsd:duration`` literal, or ``None``.

    ``None`` covers every "cannot answer" case — ffprobe absent, unreadable
    file, unparseable output, a container that does not carry a duration — so
    the caller has exactly one thing to check and the form falls back to the
    manual field.
    """
    if not ffprobe_available():
        return None
    try:
        proc = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "json",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_S,
        )
        if proc.returncode != 0:
            return None
        raw = json.loads(proc.stdout).get("format", {}).get("duration")
        if raw in (None, "", "N/A"):
            return None
        return iso8601_duration(float(raw))
    except (OSError, ValueError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


# -- video reduction on ingest (Rick, 2026-12-30) -----------------------------
#
# cwva-py is a lightweight content provider: its videos are around 10 MB, and a
# 50 MB file is too much for a phone. So a video arriving from the drop folder
# is re-encoded on the way in, at the setting `video.reduce_on_ingest` names.
# The default is "small" because the video is not the artwork; a one-minute
# 54 MB clip became 11.8 MB in 20 s. The drop folder keeps the original.
#
# Trusted side for the same reason as the probe (law 2: the worker has no exec).
# ffmpeg parses a file from outside, as ffprobe already does; it gets no stdin,
# a time limit, and writes only to a temporary file outside the sandbox.

#: setting -> (CRF, what the user is told)
VIDEO_REDUCTIONS = {
    "none": (None, "kept at its original size"),
    "high": (23, 'reduced, high quality (H.264 CRF 23, "looks the same")'),
    "small": (28, "reduced, smaller (H.264 CRF 28, some softening in fine detail)"),
}

_REDUCE_TIMEOUT_S = 900


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def reduce_video(path, setting: str) -> bytes | None:
    """A smaller H.264/AAC copy of the video at ``path``, or ``None``.

    ``None`` means "use the original": the setting is "none", ffmpeg is absent
    or failed, or the re-encode came out no smaller (an already small file).
    Never raises for a bad file; the size limit downstream still applies to
    whatever is written.
    """
    import tempfile
    from pathlib import Path

    crf = VIDEO_REDUCTIONS.get(setting, (None, ""))[0]
    if crf is None or not ffmpeg_available():
        return None
    src = Path(path)
    with tempfile.TemporaryDirectory(prefix="cwva-reduce-") as tmp:
        out = Path(tmp) / ("reduced" + (src.suffix.lower() or ".mp4"))
        if out.suffix not in (".mp4", ".m4v", ".mov"):
            out = out.with_suffix(".mp4")
        try:
            proc = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(src),
                 "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                 "-movflags", "+faststart", str(out)],
                capture_output=True, timeout=_REDUCE_TIMEOUT_S,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0 or not out.exists():
            return None
        data = out.read_bytes()
    return data if 0 < len(data) < src.stat().st_size else None
