"""A slow cloud save must not stall health or other browser requests."""
from concurrent.futures import ThreadPoolExecutor
import threading

from fastapi.testclient import TestClient

from app.config import settings
import app.main as main


def test_health_responds_during_slow_cloud_upload(monkeypatch):
    entered=threading.Event();release=threading.Event()
    def slow_save(*args):
        entered.set()
        assert release.wait(8),'Test did not release the simulated transfer'
    with TestClient(main.app) as client:
        monkeypatch.setattr(settings,'data_backend','supabase')
        monkeypatch.setattr(main,'persist_file',slow_save)
        monkeypatch.setattr(main,'delete_project_objects',lambda pid:None)
        assert client.get('/api/workspace').status_code==200
        with ThreadPoolExecutor(max_workers=2) as pool:
            upload=pool.submit(client.post,'/api/projects/upload',data={'title':'Concurrency fixture','rights_confirmed':'true'},files={'file':('sample.wav',b'fixture','audio/wav')})
            try:
                assert entered.wait(3)
                response=pool.submit(client.get,'/api/health').result(timeout=2)
                assert response.status_code==200
            finally:release.set()
            result=upload.result(timeout=5)
            assert result.status_code==201
        assert client.delete('/api/projects/'+result.json()['id']).status_code==204
