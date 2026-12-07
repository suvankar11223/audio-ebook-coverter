"""Exercise the real local pipeline using disposable storage; no provider calls."""
import io
import os
from pathlib import Path
import sys
import tempfile
import wave
from zipfile import ZipFile
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    with tempfile.TemporaryDirectory(prefix="katharu-check-") as directory:
        os.environ["DATA_DIR"] = directory
        os.environ["DATA_BACKEND"] = "local"
        os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(directory) / "check.db")
        os.environ["SARVAM_API_KEY"] = ""
        from fastapi.testclient import TestClient
        from app.main import app
        from app.database import engine

        recording = io.BytesIO()
        with wave.open(recording, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\0\0" * 32000)

        def ok(response, status=200):
            assert response.status_code == status, response.text
            return response.json()

        with TestClient(app) as client:
            assert client.get("/").status_code == 200
            assert client.post("/api/projects/upload", data={"title":"Missing consent"}, files={"file":("recording.wav",recording.getvalue(),"audio/wav")}).status_code == 422
            project = ok(client.post("/api/projects/upload", data={"title": "ଜୀବନର ମୂଲ୍ୟ", "rights_confirmed":"true", "local_only":"true"}, files={"file": ("recording.wav", recording.getvalue(), "audio/wav")}), 201)
            base = f"/api/projects/{project['id']}"
            ok(client.post(base + "/prepare"), 202)
            prepared = ok(client.get(base))
            assert prepared["stage"] == "audio_ready", prepared
            assert prepared["chunks"] and prepared["duration_seconds"] > 0
            assert client.post(base + "/transcribe").status_code == 403
            assert client.get(base + "/export/epub").status_code == 409
            project = ok(client.post(base + "/segments", json={"segments": [
                {"start_seconds": 1, "end_seconds": 2, "text": "ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।"},
                {"start_seconds": 0, "end_seconds": 1, "text": "ଜୀବନରେ ଅନେକ ଶିକ୍ଷା ଅଛି।"},
            ]}), 201)
            assert [s["start_seconds"] for s in project["segments"]] == [0, 1], project
            ids = [s["id"] for s in project["segments"]]
            assert client.post(base + "/chapters", json={"title": "   "}).status_code == 422
            chapter = ok(client.post(base + "/chapters", json={"title": "ଧୈର୍ଯ୍ୟ"}), 201)
            ok(client.post(base + "/knowledge", json={"kind": "teaching", "content": "ଧୈର୍ଯ୍ୟ ଓ ଜୀବନର ଶିକ୍ଷା", "source_segment_ids": ids}), 201)
            block_base = f"/api/chapters/{chapter['id']}/blocks"
            assert client.post(block_base, json={"text": "ବାକ୍ୟ", "source_segment_ids": ["invalid"]}).status_code == 422
            ok(client.post(block_base, json={"text": "ଜୀବନରେ ଅନେକ ଶିକ୍ଷା ଅଛି।", "source_segment_ids": ids[:1]}), 201)
            assert not ok(client.get(base + "/verification"))["publish_ready"]
            block = ok(client.post(block_base, json={"text": "ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।", "source_segment_ids": ids[1:]}), 201)
            ok(client.patch(f"/api/blocks/{block['id']}", json={"text": "ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।", "source_segment_ids": ids[1:]}))
            versions = ok(client.get(base + "/versions"))
            assert len(versions) == 1
            ok(client.post(f"/api/blocks/{block['id']}/original"))
            ok(client.post(base + f"/versions/{versions[0]['id']}/restore"))
            assert len(ok(client.get(base + "/versions"))) == 3
            assert client.patch(f"/api/blocks/{block['id']}", json={"text": " ", "source_segment_ids": ids[1:]}).status_code == 422
            assert ok(client.get(base + "/verification"))["publish_ready"]
            for format_name in ("docx", "epub"):
                response = client.get(base + "/export/" + format_name)
                assert response.status_code == 200, response.text
                assert "filename*=UTF-8''" in response.headers["content-disposition"]
                with ZipFile(io.BytesIO(response.content)) as archive:
                    if format_name == "epub":
                        assert "OEBPS/fonts/NotoSerifOriya.ttf" in archive.namelist()
                        assert "OEBPS/fonts/OFL-serif.txt" in archive.namelist()
                    for name in archive.namelist():
                        if name.endswith((".xml", ".opf", ".xhtml")):
                            ElementTree.fromstring(archive.read(name))
            assert client.get(base + "/print").status_code == 200
            assert client.delete(base).status_code == 204
            assert client.get(base).status_code == 404
        engine.dispose()
    print("PASS: upload, FFmpeg preparation, transcript ordering, input validation, source coverage, EPUB/DOCX XML, print, deletion; no cloud calls.")


if __name__ == "__main__":
    main()
