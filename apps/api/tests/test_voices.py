"""Phase 2: voices, samples, consent and deletion (sections 7, 8, 9, 13)."""

import subprocess
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import text

from app.db import get_engine
from app.services import queue, storage
from tests.conftest import new_user, user_headers

FIXTURES = Path(__file__).parent / "fixtures"


def wav_bytes(seconds: float = 10.0) -> bytes:
    """A real, decodable WAV made by ffmpeg (a tone), cached between tests."""
    FIXTURES.mkdir(exist_ok=True)
    p = FIXTURES / f"tone_{seconds}.wav"
    if not p.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}",
                        "-ac", "1", "-ar", "24000", str(p)], check=True)
    return p.read_bytes()


async def upload(client, user: str, purpose: str = "sample", data: bytes | None = None) -> str:
    data = data or wav_bytes()
    r = await client.post("/v1/uploads", headers=user_headers(user),
                          json={"purpose": purpose, "bytes": len(data), "content_type": "audio/wav"})
    assert r.status_code == 201, r.text
    put = urlparse(r.json()["put_url"])
    assert (await client.put(f"{put.path}?{put.query}", content=data)).status_code == 204
    c = await client.post(f"/v1/uploads/{r.json()['id']}/confirm", headers=user_headers(user))
    assert c.status_code == 200, c.text
    return r.json()["id"]


async def new_voice(client, user: str) -> str:
    r = await client.post("/v1/voices", headers=user_headers(user), json={"name": "My voice"})
    assert r.status_code == 201
    return r.json()["id"]


async def run_media_job(meta: dict, has_output: bool = True, duration_ms: int = 10000) -> dict:
    """Plays the media worker: claim the next job and complete it with the given scores."""
    async with get_engine().begin() as conn:
        job = await queue.claim(conn, "media")
    assert job is not None
    if has_output:
        p = storage.path_for(job["output"]["key"])
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(wav_bytes())
    async with get_engine().begin() as conn:
        assert await queue.complete(conn, job["id"], job["lease_token"], duration_ms, meta, has_output)
    return job


async def fail_media_job(code: str) -> None:
    async with get_engine().begin() as conn:
        job = await queue.claim(conn, "media")
        await queue.fail(conn, job["id"], job["lease_token"], code, retryable=False)


async def voice_with_natural(client, user: str) -> str:
    vid = await new_voice(client, user)
    up = await upload(client, user)
    r = await client.put(f"/v1/voices/{vid}/samples/natural", headers=user_headers(user, "s1"), json={"upload_id": up})
    assert r.status_code == 202, r.text
    await run_media_job({"snr_db": 40, "wer": 0})
    return vid


async def consent_attempt(client, user: str, vid: str, key: str, words: float, speaker: float) -> dict:
    c = await client.post(f"/v1/voices/{vid}/consent", headers=user_headers(user))
    assert c.status_code == 201, c.text
    up = await upload(client, user, "consent")
    r = await client.post(f"/v1/voices/{vid}/consent/{c.json()['id']}/submit", headers=user_headers(user, key),
                          json={"upload_id": up})
    assert r.status_code == 202, r.text
    await run_media_job({"transcript_score": words, "speaker_score": speaker}, has_output=False, duration_ms=0)
    return (await client.get(f"/v1/voices/{vid}", headers=user_headers(user))).json()


async def test_voice_lists_every_style_with_its_passage(client):
    user = new_user()
    vid = await new_voice(client, user)
    v = (await client.get(f"/v1/voices/{vid}", headers=user_headers(user))).json()
    assert v["status"] == "draft"
    assert [s["style"] for s in v["styles"]] == ["natural", "calm", "excited", "story", "sales", "serious"]
    assert v["styles"][0]["is_required"] and all(s["passage"] for s in v["styles"])


async def test_voices_are_private_to_their_owner(client):
    alice, bob = new_user(), new_user()
    vid = await new_voice(client, alice)
    up = await upload(client, bob)
    for method, path, body in (("GET", f"/v1/voices/{vid}", None),
                               ("PUT", f"/v1/voices/{vid}/samples/natural", {"upload_id": up}),
                               ("POST", f"/v1/voices/{vid}/consent", None),
                               ("DELETE", f"/v1/voices/{vid}", None)):
        r = await client.request(method, path, headers=user_headers(bob, "k"), json=body)
        assert r.status_code == 404, (method, path)
    assert (await client.get("/v1/voices", headers=user_headers(bob))).json() == []
    alice_up = await upload(client, alice)
    r = await client.post(f"/v1/uploads/{alice_up}/confirm", headers=user_headers(bob))
    assert r.status_code == 404


async def test_upload_that_is_not_audio_is_refused(client):
    user = new_user()
    data = b"this is not a recording at all" * 100
    r = await client.post("/v1/uploads", headers=user_headers(user),
                          json={"purpose": "sample", "bytes": len(data), "content_type": "audio/wav"})
    put = urlparse(r.json()["put_url"])
    await client.put(f"{put.path}?{put.query}", content=data)
    c = await client.post(f"/v1/uploads/{r.json()['id']}/confirm", headers=user_headers(user))
    assert c.status_code == 422 and c.json()["error"]["code"] == "UPLOAD_INVALID"
    assert not storage.exists(urlparse(r.json()["put_url"]).path.removeprefix("/v1/files/"))


def webm_bytes(seconds: float) -> bytes:
    """Like a browser recording: WebM written as a stream, so the header has no duration."""
    return subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}",
                           "-c:a", "libopus", "-f", "webm", "pipe:1"], capture_output=True, check=True).stdout


async def test_browser_webm_without_a_duration_is_measured(client):
    from app.services.audio_probe import probe
    user = new_user()
    for seconds, ok in ((12, True), (60, False)):
        data = webm_bytes(seconds)
        p = FIXTURES / "stream.webm"
        p.write_bytes(data)
        assert abs(probe(p)["duration_s"] - seconds) < 0.2
        r = await client.post("/v1/uploads", headers=user_headers(user),
                              json={"purpose": "sample", "bytes": len(data), "content_type": "audio/webm;codecs=opus"})
        put = urlparse(r.json()["put_url"])
        await client.put(f"{put.path}?{put.query}", content=data)
        c = await client.post(f"/v1/uploads/{r.json()['id']}/confirm", headers=user_headers(user))
        assert (c.status_code == 200) is ok, c.text


async def test_upload_type_and_size_are_fixed(client):
    user = new_user()
    r = await client.post("/v1/uploads", headers=user_headers(user),
                          json={"purpose": "sample", "bytes": 100, "content_type": "video/mp4"})
    assert r.status_code == 422
    r = await client.post("/v1/uploads", headers=user_headers(user),
                          json={"purpose": "sample", "bytes": 10**9, "content_type": "audio/wav"})
    assert r.status_code == 422
    data = wav_bytes()
    r = await client.post("/v1/uploads", headers=user_headers(user),
                          json={"purpose": "sample", "bytes": len(data) + 1, "content_type": "audio/wav"})
    put = urlparse(r.json()["put_url"])
    await client.put(f"{put.path}?{put.query}", content=data)
    c = await client.post(f"/v1/uploads/{r.json()['id']}/confirm", headers=user_headers(user))
    assert c.status_code == 422


async def test_sample_check_failure_keeps_no_audio(client):
    user = new_user()
    vid = await new_voice(client, user)
    up = await upload(client, user)
    await client.put(f"/v1/voices/{vid}/samples/natural", headers=user_headers(user, "s"), json={"upload_id": up})
    await fail_media_job("SAMPLE_TOO_NOISY")
    v = (await client.get(f"/v1/voices/{vid}", headers=user_headers(user))).json()
    assert v["styles"][0]["sample"] is None
    assert [k for k in storage.all_keys() if k.startswith("uploads/")] == []


async def test_consent_needs_the_natural_sample_first(client):
    user = new_user()
    vid = await new_voice(client, user)
    r = await client.post(f"/v1/voices/{vid}/consent", headers=user_headers(user))
    assert r.status_code == 409 and r.json()["error"]["code"] == "VOICE_NOT_READY"


async def test_consent_passes_with_right_words_and_voice(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    v = await consent_attempt(client, user, vid, "c1", words=1.0, speaker=0.8)
    assert v["status"] == "ready" and v["reject_reason"] is None


async def test_wrong_words_are_refused(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    v = await consent_attempt(client, user, vid, "c1", words=0.3, speaker=0.8)
    assert v["status"] == "rejected" and v["reject_reason"] == "CONSENT_WORDS_MISMATCH"


async def test_wrong_speaker_is_refused(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    v = await consent_attempt(client, user, vid, "c1", words=1.0, speaker=0.1)
    assert v["status"] == "rejected" and v["reject_reason"] == "CONSENT_VOICE_MISMATCH"


async def test_expired_phrase_is_refused(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    c = (await client.post(f"/v1/voices/{vid}/consent", headers=user_headers(user))).json()
    assert 100 < c["seconds_left"] <= 120 and 8 <= len(c["phrase"].split()) <= 12
    async with get_engine().begin() as conn:
        await conn.execute(text("update app.consents set expires_at = now() - interval '1 second' where id = :c"),
                           {"c": c["id"]})
    up = await upload(client, user, "consent")
    r = await client.post(f"/v1/voices/{vid}/consent/{c['id']}/submit", headers=user_headers(user, "k"),
                          json={"upload_id": up})
    assert r.status_code == 410 and r.json()["error"]["code"] == "CONSENT_EXPIRED"


async def test_a_phrase_works_once(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    c = (await client.post(f"/v1/voices/{vid}/consent", headers=user_headers(user))).json()
    for key in ("first", "second"):
        up = await upload(client, user, "consent")
        r = await client.post(f"/v1/voices/{vid}/consent/{c['id']}/submit", headers=user_headers(user, key),
                              json={"upload_id": up})
        if key == "first":
            assert r.status_code == 202
            await run_media_job({"transcript_score": 1, "speaker_score": 0.9}, has_output=False, duration_ms=0)
    assert r.status_code == 410


async def test_consent_recording_must_be_a_consent_upload(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    c = (await client.post(f"/v1/voices/{vid}/consent", headers=user_headers(user))).json()
    sample_upload = await upload(client, user, "sample")
    r = await client.post(f"/v1/voices/{vid}/consent/{c['id']}/submit", headers=user_headers(user, "k"),
                          json={"upload_id": sample_upload})
    assert r.status_code == 422


async def test_three_failures_lock_the_voice_for_an_hour(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    for i in range(3):
        await consent_attempt(client, user, vid, f"c{i}", words=1.0, speaker=0.1)
    r = await client.post(f"/v1/voices/{vid}/consent", headers=user_headers(user))
    assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"
    v = (await client.get(f"/v1/voices/{vid}", headers=user_headers(user))).json()
    assert v["locked_until"] is not None


async def test_deleting_a_voice_leaves_no_audio(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    await consent_attempt(client, user, vid, "c1", words=1.0, speaker=0.8)
    # a second sample still waiting to be checked, and an unfinished consent attempt
    up = await upload(client, user)
    await client.put(f"/v1/voices/{vid}/samples/calm", headers=user_headers(user, "s2"), json={"upload_id": up})
    assert any(k.startswith("uploads/") for k in storage.all_keys())

    assert (await client.delete(f"/v1/voices/{vid}", headers=user_headers(user))).status_code == 204
    assert storage.all_keys() == []
    assert (await client.get(f"/v1/voices/{vid}", headers=user_headers(user))).status_code == 404
    async with get_engine().begin() as conn:
        consent = (await conn.execute(text("select object_key, revoked_at, passed from app.consents where voice_id = :v"),
                                      {"v": vid})).one()
        pending = (await conn.execute(text("select status::text from app.jobs where payload->>'voice_id' = :v "
                                           "and payload->'params'->>'style' = 'calm'"), {"v": vid})).scalar()
    assert consent.object_key is None and consent.revoked_at is not None and consent.passed is True  # record kept
    assert pending == "cancelled"
    async with get_engine().begin() as conn:  # nothing left for a worker to pick up
        assert await queue.claim(conn, "media") is None


async def test_a_late_result_for_a_deleted_voice_is_thrown_away(client):
    user = new_user()
    vid = await new_voice(client, user)
    up = await upload(client, user)
    await client.put(f"/v1/voices/{vid}/samples/natural", headers=user_headers(user, "s"), json={"upload_id": up})
    async with get_engine().begin() as conn:
        job = await queue.claim(conn, "media")
    await client.delete(f"/v1/voices/{vid}", headers=user_headers(user))
    p = storage.path_for(job["output"]["key"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(wav_bytes())
    async with get_engine().begin() as conn:
        assert await queue.complete(conn, job["id"], job["lease_token"], 10000, {}, True) is False
    assert storage.all_keys() == []


async def test_new_natural_sample_needs_consent_again(client):
    user = new_user()
    vid = await voice_with_natural(client, user)
    await consent_attempt(client, user, vid, "c1", words=1.0, speaker=0.8)
    up = await upload(client, user)
    await client.put(f"/v1/voices/{vid}/samples/natural", headers=user_headers(user, "s2"), json={"upload_id": up})
    await run_media_job({"snr_db": 40, "wer": 0})
    v = (await client.get(f"/v1/voices/{vid}", headers=user_headers(user))).json()
    assert v["status"] == "draft"
