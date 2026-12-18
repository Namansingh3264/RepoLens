"""Run against a local, disposable API using REPOLENS_LIVE_TESTS=1."""
import io
import json
import os
import secrets
import time
import uuid
import zipfile

import httpx
import pytest

pytestmark = pytest.mark.skipif(os.getenv("REPOLENS_LIVE_TESTS") != "1", reason="requires running local API and public GitHub")


def wait_for_index(client, repo_id):
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        status = client.get(f"/repos/{repo_id}/status").raise_for_status().json()
        if status["status"] == "ready":
            return
        assert status["status"] != "failed", status["error_message"]
        time.sleep(1)
    pytest.fail("Index did not finish within four minutes")


def test_repository_workflows():
    base_url = os.getenv("REPOLENS_TEST_BASE_URL", "http://127.0.0.1:5173/api")
    assert httpx.URL(base_url).host in {"localhost", "127.0.0.1"}, "Use a disposable local API"
    with httpx.Client(base_url=base_url, timeout=240) as client:
        email = f"qa-{uuid.uuid4().hex}@example.com"
        password = secrets.token_urlsafe(24)
        client.post("/auth/signup", json={"email": email, "password": password, "full_name": "Local QA"}).raise_for_status()
        token = client.post("/auth/login", data={"username": email, "password": password}).raise_for_status().json()["access_token"]
        client.headers["Authorization"] = f"Bearer {token}"
        # This live test uploads only its generated fixture and named public repositories.
        client.headers["X-RepoLens-External"] = "allow"
        assert client.get("/auth/me").raise_for_status().json()["email"] == email
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("sample.bin", b"\0" * (2 * 1024 * 1024))
            bundle.writestr("main.py", "from arithmetic import triple\nresult = triple(7)\n")
            bundle.writestr("arithmetic.py", "def triple(value):\n    return value * 3\n")
        repo_id = client.post("/repos/upload-zip", files={"file": ("fixture.zip", archive.getvalue())}).raise_for_status().json()["id"]
        root = f"/repos/{repo_id}"
        wait_for_index(client, repo_id)
        assert len(client.get(root + "/tree").raise_for_status().json()) == 2
        graph = client.get(root + "/graph").raise_for_status().json()
        assert any(e["source"] == "main.py" and e["target"] == "arithmetic.py" for e in graph["edges"])
        assert "arithmetic.py" in client.post(root + "/generate-readme").raise_for_status().json()["readme_markdown"]
        query = "Where is triple defined?"
        session = client.post(f"/chat/{repo_id}/sessions", json={}).raise_for_status().json()["id"]
        chat = f"/chat/sessions/{session}"
        with httpx.Client(base_url=base_url, timeout=30) as other:
            account = other.post("/auth/signup", json={"email": f"other-{uuid.uuid4().hex}@example.com", "password": secrets.token_urlsafe(24)}).raise_for_status().json()
            other.headers["Authorization"] = f"Bearer {account['access_token']}"
            assert other.get(root + "/file", params={"path":"arithmetic.py"}).status_code == 404
            assert other.get(chat + "/messages").status_code == 404
            assert other.get(root + "/eval/history").status_code == 404
        response = client.post(chat + "/stream", json={"query": query}).raise_for_status()
        events = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")]
        assert events[-1]["type"] == "done"
        assert any(e["type"] == "token" and e["content"] for e in events)
        assert events[0]["citations"]
        for citation in events[0]["citations"]:
            source = client.get(root + "/file", params={"path": citation["file_path"]}).raise_for_status().json()["content"].splitlines()
            excerpt = "\n".join(source[citation["start_line"]-1:citation["end_line"]])
            assert citation["snippet"].strip() in excerpt
        assert len(client.get(chat + "/messages").raise_for_status().json()) == 2
        run = client.post(root + "/eval/run", json={"test_cases":[{"query":query,"expected_files":["arithmetic.py"]}]}).raise_for_status().json()
        assert run["results"][0]["is_hit"]
        assert client.get(root + "/eval/history").raise_for_status().json()[0]["id"] == run["id"]
        assert run["precision_at_5"] == sum(file == "arithmetic.py" for file in run["results"][0]["retrieved_files"]) / 5
        assert client.post("/repos/index-github", json={"github_url":"invalid"}).status_code == 422
        assert client.get(root + "/file", params={"path":"unindexed.py"}).status_code == 404
        assert client.post(root + "/explain-symbol", json={"file_path":"arithmetic.py","start_line":1,"end_line":2}).raise_for_status().json()["explanation"]
        client.post(root + "/reindex").raise_for_status()
        wait_for_index(client, repo_id)
        empty = io.BytesIO()
        with zipfile.ZipFile(empty, "w"):
            pass
        bad_repo = client.post("/repos/upload-zip", files={"file": ("empty.zip", empty.getvalue())}).raise_for_status().json()
        for _ in range(40):
            progress = client.get(f"/repos/{bad_repo['id']}/status").raise_for_status().json()
            if progress["status"] == "failed":
                break
            time.sleep(.25)
        assert progress["status"] == "failed" and progress["error_message"]
        client.delete(f"/repos/{bad_repo['id']}").raise_for_status()
        for name in ("octocat/Hello-World", "pallets/markupsafe"):
            repo = client.post("/repos/index-github", json={"github_url": f"https://github.com/{name}"}).raise_for_status().json()
            wait_for_index(client, repo["id"])
            assert client.get(f"/repos/{repo['id']}/tree").raise_for_status().json()
            client.delete(f"/repos/{repo['id']}").raise_for_status()
        client.delete(chat).raise_for_status()
        client.delete(root).raise_for_status()
