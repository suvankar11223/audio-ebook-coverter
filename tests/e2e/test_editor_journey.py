"""Real browser and real FFmpeg, isolated local server; no AI or production data."""
import io
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import wave
from zipfile import ZipFile

import pytest


@pytest.mark.e2e
@pytest.mark.parametrize('recording_format',['wav','mp4','mpeg','mpg'])
def test_recording_to_downloads(tmp_path,recording_format):
    from playwright.sync_api import sync_playwright, expect
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
    env={**os.environ,"APP_ENV":"test","DATA_DIR":str(tmp_path/"data"),"DATABASE_URL":"sqlite:///"+str(tmp_path/"browser.db"),"SARVAM_API_KEY":""}
    logs=(tmp_path/"server.log").open("w",encoding="utf-8")
    server=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port)],env=env,stdout=logs,stderr=logs)
    url=f"http://127.0.0.1:{port}"
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for attempt in range(60):
            try:
                with opener.open(url+"/health/ready",timeout=1) as response:
                    if response.status==200:break
            except Exception:
                if server.poll() is not None:raise RuntimeError((tmp_path/"server.log").read_text())
                time.sleep(.25)
        else:raise RuntimeError("Isolated browser test server did not become ready")
        recording=tmp_path/"sample.wav"
        with wave.open(str(recording),"wb") as audio:
            audio.setnchannels(1);audio.setsampwidth(2);audio.setframerate(16000);audio.writeframes(b"\0\0"*32000)
        if recording_format=='mp4':
            video=tmp_path/'sample.MP4'
            subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=black:s=160x90:r=10','-i',str(recording),'-t','2','-c:v','mpeg4','-c:a','aac','-shortest',str(video)],check=True,capture_output=True,timeout=30)
            recording=video
        elif recording_format in {'mpeg','mpg'}:
            video=tmp_path/('sample.'+recording_format.upper())
            subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-f','lavfi','-i','color=c=black:s=160x90:r=25','-i',str(recording),'-t','2','-c:v','mpeg2video','-c:a','mp2','-ar','44100','-f','mpeg',str(video)],check=True,capture_output=True,timeout=30)
            recording=video
        with sync_playwright() as playwright:
            kind=os.environ.get("E2E_BROWSER","chromium")
            options={"headless":True}
            if os.environ.get("E2E_CHANNEL"):options["channel"]=os.environ["E2E_CHANNEL"]
            browser=getattr(playwright,kind).launch(**options)
            context=browser.new_context(viewport={"width":390,"height":844} if os.environ.get("E2E_MOBILE")=="1" else {"width":1365,"height":900},accept_downloads=True)
            context.tracing.start(screenshots=True,snapshots=True,sources=True)
            page=context.new_page();errors=[];external_requests=[]
            page.on("pageerror",lambda error:errors.append(str(error)))
            page.on("request",lambda request:external_requests.append(request.url) if request.url.startswith(("https://","http://")) and not request.url.startswith(url) else None)
            artifacts=Path("test-results")/f"{kind}-{'mobile' if os.environ.get('E2E_MOBILE')=='1' else 'desktop'}-{recording_format}";artifacts.mkdir(parents=True,exist_ok=True)
            try:
                if recording_format=='wav':
                    page.route('**/api/workspace',lambda route:route.abort('connectionrefused'))
                page.goto(url)
                if recording_format=='wav':
                    expect(page.locator('.workspace-failure')).to_be_visible()
                    page.unroute('**/api/workspace')
                    page.get_by_role('button',name='Reconnect',exact=True).click()
                    expect(page.locator('.workspace-failure')).to_have_count(0)
                expect(page.locator('#account-form')).to_have_count(0)
                expect(page.locator('input[type=password]')).to_have_count(0)
                page.locator("#new-book").click()
                expect(page.locator("details.customize")).not_to_have_attribute("open", "")
                assert page.locator('#audio-file').get_attribute('accept') is None
                expect(page.locator('[name=speaker],[name=occasion],[name=glossary],#remember-speaker')).to_have_count(0)
                page.locator("#project-title").fill("ଜୀବନର ମୂଲ୍ୟ")
                with page.expect_file_chooser() as chooser:page.locator('.upload-drop').click()
                chooser.value.set_files(str(recording))
                page.locator("input[name=rights_confirmed]").check()
                page.locator('details.customize summary').click()
                page.locator("input[name=local_only]").check()
                page.locator("#create-button").click()
                expect(page.locator("#editor-title")).to_have_text("ଜୀବନର ମୂଲ୍ୟ",timeout=30000)
                expect(page.locator("#project-stage")).to_have_text("ଧ୍ୱନି ପ୍ରସ୍ତୁତ",timeout=30000)
                if recording_format in {'mpeg','mpg'}:
                    pid=page.evaluate('state.active.id')
                    playback=page.request.get(url+'/api/projects/'+pid+'/audio')
                    assert playback.ok and playback.headers['content-type'].startswith('audio/')
                    assert playback.body().startswith(b'RIFF')
                    normalized=tmp_path/'data'/'work'/pid/'normalized.wav'
                    normalized.unlink()
                    recovered=page.request.get(url+'/api/projects/'+pid+'/audio')
                    assert recovered.ok and recovered.body().startswith(b'RIFF')
                page.locator("#toggle-manual").click()
                page.locator("#segment-end").fill("2")
                page.locator("#segment-text").fill("ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।")
                page.locator("#segment-form button[type=submit]").click()
                expect(page.locator(".segment-row")).to_have_count(1)
                page.locator("#chapter-title-input").fill("ଧୈର୍ଯ୍ୟ")
                page.locator("#chapter-form button").click()
                expect(page.locator(".book-chapter")).to_have_count(1)
                page.locator("#knowledge-content").fill("ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।")
                page.locator("input[name=knowledge-source]").check()
                page.locator("#knowledge-form button[type=submit]").click()
                expect(page.locator("#knowledge-count")).to_have_text("1")
                page.locator(".add-block-form textarea").fill("ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।")
                page.locator(".add-block-form input[name=sources]").check()
                page.locator(".add-block-form button[type=submit]").click()
                expect(page.locator(".content-block")).to_have_text("ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।")
                page.reload()
                page.locator(".project-card").click()
                expect(page.locator(".content-block")).to_have_text("ଧୈର୍ଯ୍ୟ ରଖନ୍ତୁ।")
                for extension in ("epub","docx"):
                    with page.expect_download() as event:
                        page.locator(f'[data-export="{extension}"]').click()
                    download=event.value;assert download.suggested_filename.endswith('.'+extension)
                    target=tmp_path/("book."+extension);download.save_as(target)
                    with ZipFile(target) as archive:assert archive.testzip() is None
                assert not errors, errors
                assert not external_requests, external_requests
                page.screenshot(path=str(artifacts/"editor.png"),full_page=True)
            except Exception:
                page.screenshot(path=str(artifacts/"failure.png"),full_page=True)
                raise
            finally:
                context.tracing.stop(path=str(artifacts/"trace.zip"));browser.close()
    finally:
        server.terminate()
        try:server.wait(timeout=10)
        except subprocess.TimeoutExpired:server.kill();server.wait()
        logs.close()
