import json
from pathlib import Path

import httpx
import pytest

from app.config import settings
from app.services import audio_processing as audio
from app.services import editorial_ai as editorial
from app.services import transcription as asr


@pytest.mark.parametrize("duration", [0.1, 24, 30, 75, 10800])
def test_chunk_intervals_account_for_every_second(duration):
    chunks = audio._chunk_boundaries(duration, [(20, 21), (47, 48)])
    assert chunks[0][2] == 0 and chunks[-1][3] == duration
    for index, (start, end, core_start, core_end) in enumerate(chunks):
        assert 0 <= start <= core_start < core_end <= end <= duration
        assert end - start <= 30
        if index:
            assert chunks[index - 1][3] == core_start


def test_oversized_chunk_configuration_still_respects_provider_limit(monkeypatch):
    monkeypatch.setattr(settings, "chunk_target_seconds", 120)
    monkeypatch.setattr(settings, "chunk_overlap_seconds", 15)
    assert all(end-start <= 30 for start,end,_,_ in audio._chunk_boundaries(300, []))


def test_provider_retry_and_global_word_offsets(monkeypatch, tmp_path):
    path = tmp_path / "chunk.wav"
    path.write_bytes(b"test-only-audio")
    calls = []
    def response(*args, **kwargs):
        calls.append(kwargs)
        status = 429 if len(calls) == 1 else 200
        return httpx.Response(status, json={"words": [{"text":"ଶିକ୍ଷା।", "start": 3, "end": 4}]}, request=httpx.Request("POST", "https://test.invalid"))
    monkeypatch.setattr(asr.httpx, "post", response)
    monkeypatch.setattr(asr.time, "sleep", lambda _: None)
    result = asr._transcribe_chunk({"chunk_id": 1, "path": str(path), "start_seconds": 20, "end_seconds": 28, "core_start_seconds": 22, "core_end_seconds": 26})
    assert len(calls) == 2 and result[0]["start"] == 23


def test_provider_auth_error_does_not_retry(monkeypatch,tmp_path):
    path=tmp_path/"chunk.wav";path.write_bytes(b"fixture")
    calls=[]
    def rejected(*args,**kwargs):
        calls.append(1)
        return httpx.Response(403,text="denied",request=httpx.Request("POST","https://test.invalid"))
    monkeypatch.setattr(asr.httpx,"post",rejected)
    with pytest.raises(asr.TranscriptionError):
        asr._transcribe_chunk({"chunk_id":1,"path":str(path)})
    assert len(calls)==1


def test_long_recording_stops_new_provider_calls_after_first_failure(monkeypatch):
    monkeypatch.setattr(settings,'sarvam_api_key','test-only-key')
    calls=[]
    def failed(chunk):
        calls.append(chunk['chunk_id']);raise asr.TranscriptionError('provider unavailable')
    monkeypatch.setattr(asr,'_transcribe_chunk',failed)
    with pytest.raises(asr.TranscriptionError):asr.transcribe_chunks([{'chunk_id':index} for index in range(100)])
    assert len(calls)<=3


def test_ai_rejects_nonexistent_source_ids(monkeypatch):
    monkeypatch.setattr(editorial,"_chat_json",lambda *a,**k:{"items":[{"kind":"teaching","content":"unsupported", "source_segment_ids":["fake"]}]})
    assert editorial.suggest_knowledge([{"id":"real","start_seconds":0,"end_seconds":1,"text":"ଶିକ୍ଷା।"}])==[]


def test_invalid_ai_json_is_an_actionable_failure(monkeypatch):
    monkeypatch.setattr(settings,"sarvam_api_key","test-key")
    monkeypatch.setattr(editorial.httpx,"post",lambda *a,**k:httpx.Response(200,json={"choices":[{"message":{"content":"not JSON"}}]},request=httpx.Request("POST","https://test.invalid")))
    with pytest.raises(editorial.EditorialAIError):
        editorial._chat_json("editor", "source")
