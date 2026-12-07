import json
import re
import subprocess
from uuid import uuid4
from pathlib import Path

from app.config import settings


class AudioProcessingError(RuntimeError):
    pass


def browser_playback(original:Path,output_dir:Path)->Path:
    """Keep MPEG originals; use seekable PCM WAV for browser playback compatibility."""
    if original.suffix.lower() not in {'.mpeg','.mpg'}:return original
    normalized=output_dir/'normalized.wav'
    if normalized.is_file():return normalized
    playback=output_dir/'playback.wav'
    if playback.is_file():return playback
    output_dir.mkdir(parents=True,exist_ok=True)
    temporary=output_dir/('.playback-'+uuid4().hex+'.wav')
    try:
        _run(['ffmpeg','-y','-hide_banner','-i',str(original),'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(temporary)])
        temporary.replace(playback)
    finally:temporary.unlink(missing_ok=True)
    return playback


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=None, check=False)
    except FileNotFoundError as exc:
        raise AudioProcessingError(f"Required media tool was not found: {command[0]}") from exc
    if result.returncode:
        detail = result.stderr.strip()[-1800:]
        raise AudioProcessingError(detail or f"{command[0]} exited with status {result.returncode}")
    return result


def probe(path: Path) -> dict:
    result = _run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    info = json.loads(result.stdout)
    audio = next((stream for stream in info.get("streams", []) if stream.get("codec_type") == "audio"), None)
    if not audio:
        raise AudioProcessingError("No audio stream was found in this recording.")
    return {
        "duration_seconds": float(info.get("format", {}).get("duration") or audio.get("duration") or 0),
        "audio_codec": audio.get("codec_name"),
        "audio_sample_rate": int(audio.get("sample_rate") or 0),
        "channels": int(audio.get("channels") or 0),
    }


def _silence_ranges(path: Path) -> list[tuple[float, float]]:
    try:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-32dB:d=0.45", "-f", "null", "-"],
            capture_output=True, text=True, timeout=None, check=False,
        )
    except FileNotFoundError:
        return []
    if result.returncode:
        raise AudioProcessingError(result.stderr.strip()[-1200:] or "FFmpeg could not inspect silence boundaries.")
    log = result.stderr
    starts = [float(value) for value in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(value) for value in re.findall(r"silence_end: ([\d.]+)", log)]
    return [(starts[index], ends[index]) for index in range(min(len(starts), len(ends))) if ends[index] > starts[index]]


def _chunk_boundaries(duration: float, silences: list[tuple[float, float]]) -> list[tuple[float, float, float, float]]:
    target = min(24, max(10, settings.chunk_target_seconds))
    overlap = max(0, min(settings.chunk_overlap_seconds, 3, target // 4))
    boundaries: list[tuple[float, float, float, float]] = []
    start = 0.0
    while start < duration:
        ideal = start + target
        if ideal >= duration:
            end = duration
        else:
            candidates = [((left + right) / 2) for left, right in silences if left >= start + target * 0.55 and right <= ideal and right >= ideal - target * 0.22]
            end = min(candidates, key=lambda point: abs(point - ideal)) if candidates else ideal
        chunk_start = max(0, start - (overlap if start else 0))
        chunk_end = min(duration, end + (overlap if end < duration else 0))
        boundaries.append((chunk_start, chunk_end, start, end))
        if end <= start:
            break
        start = end
    return boundaries


def preprocess(original: Path, output_dir: Path, existing_chunks: list[dict] | None = None, on_chunk=None) -> tuple[Path, dict, list[dict]]:
    output_dir.mkdir(parents=True, exist_ok=True)
    metadata = probe(original)
    if metadata["duration_seconds"] > settings.max_recording_duration_seconds:
        raise AudioProcessingError("Recording duration exceeds the configured limit.")
    normalized = output_dir / "normalized.wav"
    if not normalized.is_file() or not normalized.stat().st_size:
        temporary = output_dir / ".normalized.working.wav"
        _run(["ffmpeg", "-y", "-hide_banner", "-i", str(original), "-vn", "-ac", "1", "-ar", "16000", "-af", "loudnorm=I=-18:TP=-1.5:LRA=11,afftdn=nf=-25", "-c:a", "pcm_s16le", str(temporary)])
        temporary.replace(normalized)
    duration = metadata["duration_seconds"]
    if duration <= 0:
        metadata.update(probe(normalized))
        duration = metadata["duration_seconds"]
    if duration <= 0:
        raise AudioProcessingError("The recording has no measurable audio duration.")
    ranges = _chunk_boundaries(duration, _silence_ranges(normalized))
    chunks_dir = output_dir / "chunks"
    chunks_dir.mkdir(exist_ok=True)
    old_by_id = {item.get("chunk_id"): item for item in (existing_chunks or [])}
    chunks = []
    for index, (start, end, core_start, core_end) in enumerate(ranges):
        chunk_path = chunks_dir / f"chunk_{index + 1:05d}.wav"
        previous = old_by_id.get(index + 1)
        reusable = previous and abs(previous.get("core_start_seconds", -1) - core_start) < 0.01 and abs(previous.get("core_end_seconds", -1) - core_end) < 0.01 and Path(previous.get("path", "")).is_file()
        if not reusable:
            temporary = chunks_dir / f".chunk_{index + 1:05d}.working.wav"
            try:
                _run(["ffmpeg", "-y", "-hide_banner", "-ss", f"{start:.3f}", "-i", str(normalized), "-t", f"{end - start:.3f}", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(temporary)])
                temporary.replace(chunk_path)
            except Exception:
                temporary.unlink(missing_ok=True)
                raise
        chunk = {"chunk_id": index + 1, "start_seconds": round(start, 3), "end_seconds": round(end, 3), "core_start_seconds": round(core_start, 3), "core_end_seconds": round(core_end, 3), "overlap_seconds": settings.chunk_overlap_seconds if start else 0, "path": str(chunk_path), "status": "ready"}
        chunks.append(chunk)
        if on_chunk:
            on_chunk(index, chunk)
    return normalized, metadata, chunks
