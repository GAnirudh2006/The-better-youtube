import os, secrets
import numpy as np
import pytest
from app import create_app
from storage import Store, Layer
from engine import top, catalog, words


@pytest.fixture(scope="session")
def layer():
    return Layer(os.getenv("BACKEND") == "polyglot")


@pytest.fixture
def client(tmp_path, layer):
    store = Store(
        None if os.getenv("BACKEND") == "polyglot" else tmp_path / "temp.sqlite"
    )
    a = create_app(store, layer)
    a.testing = True
    return a.test_client()


def post(c, path, **data):
    c.get("/health")
    with c.session_transaction() as state:
        data["csrf"] = state["csrf"]
    return c.post(path, data=data, follow_redirects=True)


def signup(c):
    u = "tester_" + secrets.token_hex(6)
    assert u.encode() in post(c, "/register", username=u, password="test-secret").data
    return u


def test_input():
    rows = catalog()
    assert len(rows) == len({r["id"] for r in rows}) == 549
    assert words("POKÉMON") == ["pokemon"]


def test_cutoff():
    assert top(np.array([1, 2, 2, 0]), 1) == [1]
    assert top(np.array([1, 2]), 20) == [1, 0]
    assert top(np.array([]), 2) == []


def test_vectors(layer):
    x = layer.index
    assert x.vec.shape == (549, 384)
    assert np.allclose(np.linalg.norm(x.vec, axis=1), 1, atol=1e-5)
    assert x.search("people waiting to withdraw money", "semantic")
    assert x.search("pokemon", "keyword")[0]["channel"].startswith("The Official")
    assert not x.search("   ")
    assert not x.search("zzzzzzzzzzzzz", "keyword")


@pytest.mark.parametrize("mode", ["keyword", "hybrid", "semantic"])
def test_api(client, mode):
    out = client.get(
        "/api/search", query_string=dict(q="cash shortage", mode=mode, k=6)
    ).json
    assert len(out["results"]) == 6
    scores = [r["score"] for r in out["results"]]
    assert scores == sorted(scores, reverse=True)
    assert client.get("/api/search?q=abc&k=0").status_code == 400
    assert client.get("/search?mode=xxx").status_code == 400


def test_filter(client):
    out = client.get("/api/search?q=bank&channel=NDTV&sort=views").json["results"]
    assert out and all(r["channel"] == "NDTV" for r in out)
    assert [r["views"] for r in out] == sorted([r["views"] for r in out], reverse=True)


def test_graph(layer):
    idx = layer.index
    for v in idx.rows[::55]:
        vid = v["id"]
        a = layer.walk(vid)
        assert vid not in a and a == pytest.approx(idx.walk(vid))
        items = idx.recommend([], vid, layer.walk)
        assert len(set(x["id"] for x in items)) == 12


def test_feedback(layer):
    idx = layer.index
    first = idx.recommend([dict(video="3-144RjSRWI", clicks=4, liked=1, saved=0)])
    second = idx.recommend([dict(video="5RRIQvViQw0", clicks=4, liked=1, saved=0)])
    assert first != second and "3-144RjSRWI" not in {r["id"] for r in first}
    v = idx.rows[0]["id"]
    base = idx.recommend([], v)
    after = idx.recommend([dict(video=base[6]["id"], clicks=8, liked=1, saved=0)], v)
    assert base != after


def test_csrf(client):
    assert client.post("/register", data={"username": "a"}).status_code == 400
    assert client.get("/library/history").status_code == 302
    assert client.get("/video?video_id=bad").status_code == 404
    assert b"<script>alert(1)" not in client.get("/search?q=<script>alert(1)").data


def test_auth(client):
    name = signup(client)
    post(client, "/logout")
    assert (
        b"already taken"
        in post(client, "/register", username=name, password="test-secret").data
    )
    assert (
        b"Check your"
        in post(client, "/login", username=name, password="wrongpass").data
    )
    assert (
        name.encode()
        in post(client, "/login", username=name, password="test-secret").data
    )


def test_activity(client):
    signup(client)
    vid = "3-144RjSRWI"
    for action, section in [
        ("open", "history"),
        ("liked", "liked"),
        ("saved", "saved"),
    ]:
        post(client, "/activity/" + action, id=vid)
        assert vid.encode() in client.get("/library/" + section).data
    assert vid.encode() not in client.get("/library/personal").data
    assert vid.encode() not in post(client, "/activity/clear").data
    assert vid.encode() in client.get("/library/saved").data
    post(client, "/activity/liked", id=vid)
    assert vid.encode() not in client.get("/library/liked").data
    post(client, "/logout")
    signup(client)
    assert vid.encode() not in client.get("/library/saved").data


def test_pages(client):
    assert b"/search?" in client.get("/").data
    assert b"/search?" in client.get("/search?q=music").data
    assert (
        b"youtube-nocookie.com/embed/" in client.get("/video?video_id=3-144RjSRWI").data
    )
    assert client.get("/health").json["videos"] == 549
