import re
import time
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from pathlib import Path

import httpx

from app.config import settings


class TranscriptionError(RuntimeError):
    pass


def _transcribe_chunk(chunk: dict) -> list[dict]:
    path = Path(chunk["path"])
    fields = {
        "model": "saaras:v4",
        "mode": "transcribe",
        "language_code": "od-IN",
        "timestamp_granularity": "word",
    }
    for attempt in range(4):
        try:
            with path.open("rb") as audio:
                response = httpx.post(
                    f"{settings.sarvam_api_base.rstrip('/')}/speech-to-text",
                    headers={"api-subscription-key": settings.sarvam_api_key},
                    data=fields,
                    files={"file": (path.name, audio, "audio/wav")},
                    timeout=180.0,
                )
            if response.status_code == 429 or response.status_code >= 500:
                if attempt < 3:
                    time.sleep(2 ** attempt)
                    continue
            if response.is_error:
                raise TranscriptionError(f"Sarvam rejected chunk {chunk['chunk_id']} ({response.status_code}): {response.text[:400]}")
            response.raise_for_status()
            payload = response.json()
            words = payload.get("words", [])
            if not words and payload.get("transcript"):
                # Keep the output visible when a provider response omits word times.
                return [{"text": payload["transcript"], "start": chunk["start_seconds"], "end": chunk["end_seconds"]}]
            core_start = chunk.get("core_start_seconds", chunk["start_seconds"]) - chunk["start_seconds"]
            core_end = chunk.get("core_end_seconds", chunk["end_seconds"]) - chunk["start_seconds"]
            retained = []
            for word in words:
                start, end = float(word.get("start", 0)), float(word.get("end", 0))
                midpoint = (start + end) / 2
                if core_start - 0.03 <= midpoint < core_end + 0.03:
                    retained.append({"text": str(word.get("text", "")).strip(), "start": chunk["start_seconds"] + start, "end": chunk["start_seconds"] + end})
            return retained
        except TranscriptionError:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            if attempt == 3:
                raise TranscriptionError(f"Chunk {chunk['chunk_id']} failed: {exc}") from exc
            time.sleep(2 ** attempt)
    raise TranscriptionError(f"Chunk {chunk['chunk_id']} failed after retries")


def sentence_segments(words: list[dict]) -> list[dict]:
    output, current = [], []
    for word in words:
        text = word["text"]
        if not text:
            continue
        current.append(word)
        if re.search(r"[।!?\.॥]$", text) or sum(len(row['text']) for row in current)>=1800 or current[-1]['end']-current[0]['start']>=45:
            output.append({"text": " ".join(row["text"] for row in current), "start_seconds": current[0]["start"], "end_seconds": current[-1]["end"]})
            current = []
    if current:
        output.append({"text": " ".join(row["text"] for row in current), "start_seconds": current[0]["start"], "end_seconds": current[-1]["end"]})
    return output


def transcribe_chunks(chunks: list[dict], on_chunk=None) -> list[dict]:
    if not settings.sarvam_api_key:
        raise TranscriptionError("Sarvam is not configured. Set SARVAM_API_KEY in your .env file.")
    if not chunks:
        raise TranscriptionError("No prepared audio chunks are available.")
    completed: dict[int, list[dict]] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        remaining=iter(enumerate(chunks));futures={};failures=[]
        def submit_next():
            try:index,chunk=next(remaining)
            except StopIteration:return False
            futures[pool.submit(_transcribe_chunk,chunk)]=index;return True
        for _ in range(min(3,len(chunks))):submit_next()
        while futures:
            done,_=wait(futures,return_when=FIRST_COMPLETED)
            for future in done:
                index=futures.pop(future)
                try:
                    result=future.result();completed[index]=result
                    if on_chunk:on_chunk(index,result)
                except Exception as error:failures.append(error)
            # Do not queue a whole long recording against an invalid key or failed provider.
            # Already running successes still commit their checkpoints before returning.
            if not failures:
                for _ in range(3-len(futures)):
                    if not submit_next():break
        if failures:
            raise TranscriptionError(str(failures[0]))
    results = [completed[index] for index in range(len(chunks))]
    return sentence_segments([word for result in results for word in result])
