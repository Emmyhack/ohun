"""Phase 3: script to voiceover. Lines, takes, fixing one line, pronunciation, credit (sections 2, 7, 8)."""

from uuid import UUID

from sqlalchemy import text

from app.db import get_engine
from app.services import credits, queue, storage
from tests.conftest import new_user, user_headers

SCRIPT = "Good morning Lagos. Today I want to show you something new.\nIt costs ₦2,500. It sounds exactly like me."


async def ready_voice(user: str, styles=("natural",), status: str = "ready") -> str:
    """A voice that has passed consent, made directly in the database (phase 2 tests cover the real path)."""
    async with get_engine().begin() as conn:
        vid = (await conn.execute(text(
            "insert into app.voices (owner_id, name, status) values (:o, 'Test', cast(:s as app.voice_status)) "
            "returning id"), {"o": user, "s": status})).scalar()
        for st in styles:
            key = f"samples/{vid}/{st}.wav"
            p = storage.path_for(key)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"RIFF")
            await conn.execute(text(
                "insert into app.voice_samples (voice_id, style, object_key, transcript, duration_ms) "
                "values (:v, cast(:s as app.style_key), :k, 'the passage', 10000)"), {"v": vid, "s": st, "k": key})
        await credits.grant(conn, user, 10 * 60 * 1000)
    return str(vid)


async def new_project(client, user: str, voice_id: str | None, script: str = SCRIPT) -> dict:
    r = await client.post("/v1/projects", headers=user_headers(user), json={"voice_id": voice_id})
    assert r.status_code == 201, r.text
    r = await client.put(f"/v1/projects/{r.json()['id']}/script", headers=user_headers(user), json={"script": script})
    assert r.status_code == 200, r.text
    return r.json()


async def finish_next_job(spoken_words: int | None = None, duration_ms: int = 2000) -> dict:
    """Plays the qwen worker: one timing per spoken word, evenly spaced."""
    async with get_engine().begin() as conn:
        job = await queue.claim(conn, "qwen")
    assert job is not None
    n = spoken_words if spoken_words is not None else len(job["params"]["text"].split())
    step = duration_ms // max(1, n)
    words = [{"start_ms": i * step, "end_ms": duration_ms if i == n - 1 else (i + 1) * step} for i in range(n)]
    p = storage.path_for(job["output"]["key"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"RIFF")
    async with get_engine().begin() as conn:
        assert await queue.complete(conn, job["id"], job["lease_token"], duration_ms,
                                    {"words": words, "wer": 0.0, "needs_review": False, "seed": 7})
    return job


async def make_all(client, user: str, project_id: str, key: str = "g1") -> list[dict]:
    r = await client.post(f"/v1/projects/{project_id}/generate", headers=user_headers(user, key))
    assert r.status_code == 202, r.text
    for _ in r.json()["jobs"]:
        await finish_next_job()
    return r.json()["jobs"]


async def project(client, user: str, pid: str) -> dict:
    r = await client.get(f"/v1/projects/{pid}", headers=user_headers(user))
    assert r.status_code == 200, r.text
    return r.json()


async def test_script_becomes_lines(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user))
    assert [ln["text"] for ln in p["lines"]] == [
        "Good morning Lagos.", "Today I want to show you something new.", "It costs ₦2,500.", "It sounds exactly like me."]
    assert p["lines_to_make"] == 4 and p["cost_ms"] > 0 and p["voice_ready"]


async def test_make_voiceover_then_fix_one_line_without_changing_the_others(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user))
    jobs = await make_all(client, user, p["id"])
    assert len(jobs) == 4
    before = await project(client, user, p["id"])
    assert before["lines_to_make"] == 0 and all(ln["active_take"] for ln in before["lines"])

    line = before["lines"][2]
    r = await client.post(f"/v1/segments/{line['id']}/takes", headers=user_headers(user, "fix"))
    assert r.status_code == 202
    await finish_next_job()
    after = await project(client, user, p["id"])
    for b, a in zip(before["lines"], after["lines"]):
        if b["id"] == line["id"]:
            assert a["active_take"]["id"] != b["active_take"]["id"] and a["take_count"] == 2  # old take kept
        else:
            assert a["active_take"]["id"] == b["active_take"]["id"] and a["take_count"] == 1


async def test_editing_the_script_keeps_takes_of_unchanged_lines(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user))
    await make_all(client, user, p["id"])
    before = {ln["text"]: ln for ln in (await project(client, user, p["id"]))["lines"]}
    edited = SCRIPT.replace("something new", "something better") + "\nA brand new last line."
    r = await client.put(f"/v1/projects/{p['id']}/script", headers=user_headers(user), json={"script": edited})
    lines = r.json()["lines"]
    assert len(lines) == 5
    assert lines[0]["id"] == before["Good morning Lagos."]["id"] and not lines[0]["needs_making"]
    # the edited line keeps its old audio, marked changed, until a new take is ready
    assert lines[1]["is_changed"] and lines[1]["active_take"]["text_snapshot"].endswith("something new.")
    assert lines[4]["active_take"] is None and lines[4]["needs_making"]
    assert r.json()["lines_to_make"] == 2

    r = await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g2"))
    assert len(r.json()["jobs"]) == 2


async def test_generate_with_the_same_key_returns_the_same_jobs(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user))
    a = await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "same"))
    b = await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "same"))
    assert {j["id"] for j in a.json()["jobs"]} == {j["id"] for j in b.json()["jobs"]}
    c = await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "other"))
    assert c.json()["jobs"] == []  # already being made
    assert (await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user))).status_code == 400


async def test_highlight_timings_point_at_the_users_words(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user), script="It costs ₦2,500.")
    r = await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g"))
    job = await finish_next_job(duration_ms=3000)
    assert job["params"]["text"] == "It costs two thousand five hundred naira."
    take = (await project(client, user, p["id"]))["lines"][0]["active_take"]
    assert [w["i"] for w in take["words"]] == [0, 1, 2]  # "It", "costs", "₦2,500."
    starts = [w["start"] for w in take["words"]]
    assert starts == sorted(starts) and take["words"][2]["end"] == 3000
    assert r.status_code == 202


async def test_charged_for_the_real_length(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user), script="Hello there.")
    before = (await client.get("/v1/credits", headers=user_headers(user))).json()["balance_ms"]
    await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g"))
    await finish_next_job(duration_ms=1234)
    after = (await client.get("/v1/credits", headers=user_headers(user))).json()["balance_ms"]
    assert before - after == 1234


async def test_not_enough_credit_makes_nothing(client):
    user = new_user()
    vid = await ready_voice(user)
    async with get_engine().begin() as conn:
        await conn.execute(text("delete from app.credit_ledger where owner_id = :o"), {"o": user})
        await credits.grant(conn, user, 2000)  # enough for one line, not four
    p = await new_project(client, user, vid)
    r = await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g"))
    assert r.status_code == 402 and r.json()["error"]["code"] == "INSUFFICIENT_CREDIT"
    async with get_engine().begin() as conn:
        assert await queue.claim(conn, "qwen") is None
    assert (await client.get("/v1/credits", headers=user_headers(user))).json()["balance_ms"] == 2000


async def test_only_a_ready_voice_of_your_own_can_speak(client):
    user, other = new_user(), new_user()
    p = await new_project(client, user, await ready_voice(user, status="draft"))
    r = await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "VOICE_NOT_READY"
    theirs = await ready_voice(other)
    r = await client.post("/v1/projects", headers=user_headers(user), json={"voice_id": theirs})
    assert r.status_code == 404
    r = await client.patch(f"/v1/projects/{p['id']}", headers=user_headers(user), json={"voice_id": theirs})
    assert r.status_code == 404
    none = await new_project(client, user, None)
    r = await client.post(f"/v1/projects/{none['id']}/generate", headers=user_headers(user, "g2"))
    assert r.status_code == 409


async def test_missing_style_uses_natural_and_says_so(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user, styles=("natural", "excited")), script="Wow!")
    line = p["lines"][0]
    r = await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"style": "story"})
    assert r.json()["style"] == "story" and r.json()["style_available"] is False
    r = await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"style": "excited"})
    assert r.json()["style_available"] is True
    await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"style": "story"})
    await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g"))
    job = await finish_next_job()
    assert job["params"]["style_used"] == "natural"
    take = (await project(client, user, p["id"]))["lines"][0]["active_take"]
    assert take["style"] == "story"


async def test_changing_style_or_text_needs_a_new_take(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user, styles=("natural", "calm")), script="Hello.")
    await make_all(client, user, p["id"])
    line = (await project(client, user, p["id"]))["lines"][0]
    r = await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"style": "calm"})
    assert r.json()["is_changed"]
    await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"style": "natural"})
    r = await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"pause_after_ms": 800})
    assert not r.json()["is_changed"] and r.json()["pause_after_ms"] == 800  # a pause needs no new take
    r = await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"text": "Hello, Lagos."})
    assert r.json()["is_changed"]


async def test_choose_an_older_take(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user), script="Hello.")
    await make_all(client, user, p["id"])
    line = (await project(client, user, p["id"]))["lines"][0]
    await client.post(f"/v1/segments/{line['id']}/takes", headers=user_headers(user, "again"))
    await finish_next_job()
    line = (await project(client, user, p["id"]))["lines"][0]
    oldest = line["takes"][-1]["id"]
    r = await client.patch(f"/v1/segments/{line['id']}", headers=user_headers(user), json={"active_take_id": oldest})
    assert r.json()["active_take"]["id"] == oldest
    other = new_user()
    p2 = await new_project(client, other, await ready_voice(other), script="Hi.")
    r = await client.patch(f"/v1/segments/{p2['lines'][0]['id']}", headers=user_headers(other),
                           json={"active_take_id": oldest})
    assert r.status_code == 404  # a take from another line, let alone another user


async def test_line_too_long(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user), script="Hello.")
    r = await client.patch(f"/v1/segments/{p['lines'][0]['id']}", headers=user_headers(user), json={"text": "a " * 200})
    assert r.status_code == 422 and r.json()["error"]["code"] == "LINE_TOO_LONG"
    r = await client.put(f"/v1/projects/{p['id']}/script", headers=user_headers(user), json={"script": "word " * 80})
    assert r.json()["error"]["code"] == "LINE_TOO_LONG"


async def test_projects_and_lines_are_private(client):
    alice, bob = new_user(), new_user()
    p = await new_project(client, alice, await ready_voice(alice))
    seg = p["lines"][0]["id"]
    for method, path, body in (
        ("GET", f"/v1/projects/{p['id']}", None), ("PATCH", f"/v1/projects/{p['id']}", {"title": "x"}),
        ("DELETE", f"/v1/projects/{p['id']}", None), ("PUT", f"/v1/projects/{p['id']}/script", {"script": "x"}),
        ("POST", f"/v1/projects/{p['id']}/generate", None), ("PATCH", f"/v1/segments/{seg}", {"text": "x"}),
        ("POST", f"/v1/segments/{seg}/takes", None),
    ):
        r = await client.request(method, path, headers=user_headers(bob, "k"), json=body)
        assert r.status_code == 404, (method, path, r.status_code)
    assert (await client.get("/v1/projects", headers=user_headers(bob))).json() == []


async def test_pronunciation_list_shapes_what_is_said(client):
    user = new_user()
    r = await client.post("/v1/pronunciations", headers=user_headers(user), json={"term": "Ohun", "say_as": "oh hoon"})
    assert r.status_code == 201
    pid = r.json()["id"]
    dup = await client.post("/v1/pronunciations", headers=user_headers(user), json={"term": "OHUN", "say_as": "x"})
    assert dup.status_code == 409
    other = new_user()
    assert (await client.get("/v1/pronunciations", headers=user_headers(other))).json() == []
    assert (await client.delete(f"/v1/pronunciations/{pid}", headers=user_headers(other))).status_code == 404
    p = await new_project(client, user, await ready_voice(user), script="Welcome to Ohun.")
    await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g"))
    job = await finish_next_job()
    assert job["params"]["text"] == "Welcome to oh hoon."
    take = (await project(client, user, p["id"]))["lines"][0]["active_take"]
    assert [w["i"] for w in take["words"]] == [0, 1, 2]
    r = await client.patch(f"/v1/pronunciations/{pid}", headers=user_headers(user), json={"say_as": "oh-hoon"})
    assert r.json()["say_as"] == "oh-hoon"


async def test_a_line_removed_while_being_made_throws_the_result_away(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user), script="Keep this.")
    await make_all(client, user, p["id"])
    await client.put(f"/v1/projects/{p['id']}/script", headers=user_headers(user), json={"script": "Keep this.\nDrop this."})
    await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g2"))
    async with get_engine().begin() as conn:
        job = await queue.claim(conn, "qwen")
    assert job["params"]["text"] == "Drop this."
    await client.put(f"/v1/projects/{p['id']}/script", headers=user_headers(user), json={"script": "Keep this."})
    p2 = storage.path_for(job["output"]["key"])
    p2.parent.mkdir(parents=True, exist_ok=True)
    p2.write_bytes(b"RIFF")
    async with get_engine().begin() as conn:
        ok = await queue.complete(conn, job["id"], job["lease_token"], 1000, {"words": []})
    assert ok is False  # cancelled with its line, so the result is refused
    assert not storage.exists(job["output"]["key"])
    assert (await project(client, user, p["id"]))["lines"][0]["take_count"] == 1


async def test_deleting_a_project_erases_its_audio(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user))
    await make_all(client, user, p["id"])
    keys = [k for k in storage.all_keys() if k.startswith("jobs/")]
    assert len(keys) == 4
    assert (await client.delete(f"/v1/projects/{p['id']}", headers=user_headers(user))).status_code == 204
    assert [k for k in storage.all_keys() if k.startswith("jobs/")] == []


async def test_deleting_a_voice_erases_the_takes_made_with_it(client):
    user = new_user()
    vid = await ready_voice(user)
    p = await new_project(client, user, vid)
    await make_all(client, user, p["id"])
    assert (await client.delete(f"/v1/voices/{vid}", headers=user_headers(user))).status_code == 204
    assert storage.all_keys() == []
    after = await project(client, user, p["id"])
    assert all(ln["active_take"] is None and ln["take_count"] == 0 for ln in after["lines"])
    assert after["voice_id"] is not None and after["voice_name"] is None and not after["voice_ready"]
    assert UUID(after["id"])


async def test_a_failed_line_says_so_and_returns_the_credit(client):
    user = new_user()
    p = await new_project(client, user, await ready_voice(user), script="Hello.")
    before = (await client.get("/v1/credits", headers=user_headers(user))).json()["balance_ms"]
    await client.post(f"/v1/projects/{p['id']}/generate", headers=user_headers(user, "g"))
    async with get_engine().begin() as conn:
        job = await queue.claim(conn, "qwen")
        await queue.fail(conn, job["id"], job["lease_token"], "ENGINE_FAILED", retryable=False)
    line = (await project(client, user, p["id"]))["lines"][0]
    assert "credit was returned" in line["last_error"] and line["needs_making"] and line["pending_job"] is None
    assert (await client.get("/v1/credits", headers=user_headers(user))).json()["balance_ms"] == before
    await client.post(f"/v1/segments/{line['id']}/takes", headers=user_headers(user, "again"))
    await finish_next_job()
    assert (await project(client, user, p["id"]))["lines"][0]["last_error"] is None
