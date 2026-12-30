"""Section 13: owner isolation, idempotent job creation, error codes reachable in phase 1."""

import time
from urllib.parse import urlparse

from app.services import storage
from tests.conftest import new_user, token_for, user_headers


async def start(client, user: str, key: str = "k1"):
    return await client.post("/v1/dev/fake-jobs", headers=user_headers(user, key))


async def test_signed_out_request_gets_error_shape(client):
    r = await client.get("/v1/credits")
    assert r.status_code == 401
    err = r.json()["error"]
    assert err["code"] == "UNAUTHENTICATED" and err["message"] and err["request_id"]


async def test_bad_tokens_are_refused(client):
    for tok in (token_for("u", exp=int(time.time()) - 10), token_for("u", aud="http://elsewhere"), "not-a-jwt"):
        r = await client.get("/v1/credits", headers={"authorization": f"Bearer {tok}"})
        assert r.status_code == 401


async def test_starting_a_job_needs_an_idempotency_key(client):
    r = await client.post("/v1/dev/fake-jobs", headers=user_headers(new_user()))
    assert r.status_code == 400 and r.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"


async def test_same_idempotency_key_returns_the_same_job(client):
    user = new_user()
    a, b = await start(client, user), await start(client, user)
    assert a.status_code == b.status_code == 202
    assert a.json()["id"] == b.json()["id"]
    credit = (await client.get("/v1/credits", headers=user_headers(user))).json()
    assert credit["balance_ms"] == 10 * 60 * 1000 - 3000  # reserved once


async def test_owner_isolation_returns_404(client):
    alice, bob = new_user(), new_user()
    job = (await start(client, alice)).json()
    for method, path in (("GET", f"/v1/jobs/{job['id']}"), ("POST", f"/v1/jobs/{job['id']}/cancel")):
        r = await client.request(method, path, headers=user_headers(bob))
        assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert (await client.get(f"/v1/jobs/{job['id']}", headers=user_headers(alice))).status_code == 200


async def test_same_key_for_two_users_makes_two_jobs(client):
    a, b = await start(client, new_user(), "same"), await start(client, new_user(), "same")
    assert a.json()["id"] != b.json()["id"]


async def test_cancel_returns_credit(client):
    user = new_user()
    job = (await start(client, user)).json()
    r = await client.post(f"/v1/jobs/{job['id']}/cancel", headers=user_headers(user))
    assert r.json()["status"] == "cancelled"
    assert (await client.get("/v1/credits", headers=user_headers(user))).json()["balance_ms"] == 10 * 60 * 1000
    again = await client.post(f"/v1/jobs/{job['id']}/cancel", headers=user_headers(user))
    assert again.status_code == 409


async def test_worker_routes_need_a_worker_token(client):
    for path in ("claim", "heartbeat", "complete", "fail"):
        r = await client.post(f"/internal/jobs/{path}", headers=user_headers(new_user()))
        assert r.status_code == 401


async def test_full_fake_job_through_the_api(client, worker):
    user = new_user()
    job = (await start(client, user)).json()
    claimed = await client.post("/internal/jobs/claim", headers=worker)
    assert claimed.status_code == 200
    c = claimed.json()
    put = urlparse(c["output"]["put_url"])
    assert (await client.put(f"{put.path}?{put.query}", content=b"RIFFfake")).status_code == 204
    done = await client.post("/internal/jobs/complete", headers=worker,
                             json={"id": c["id"], "lease_token": c["lease_token"], "duration_ms": 1500})
    assert done.json() == {"ok": True}
    got = (await client.get(f"/v1/jobs/{job['id']}", headers=user_headers(user))).json()
    assert got["status"] == "succeeded" and got["duration_ms"] == 1500
    audio = urlparse(got["audio_url"])
    assert (await client.get(f"{audio.path}?{audio.query}")).content == b"RIFFfake"
    assert (await client.post("/internal/jobs/claim", headers=worker)).status_code == 204


async def test_signed_links_cannot_be_tampered_or_reused_late(client):
    key = storage.new_key("t")
    p = storage.path_for(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x")
    good = urlparse(storage.signed_url("GET", key))
    assert (await client.get(f"{good.path}?{good.query}")).status_code == 200
    other = storage.new_key("t")
    assert (await client.get(f"/v1/files/{other}?{good.query}")).status_code == 404
    old = int(time.time()) - 1
    assert (await client.get(f"{good.path}?expires={old}&sig={storage._sign('GET', key, old)}")).status_code == 404
    put_with_get_sig = await client.put(f"{good.path}?{good.query}", content=b"y")
    assert put_with_get_sig.status_code == 404
