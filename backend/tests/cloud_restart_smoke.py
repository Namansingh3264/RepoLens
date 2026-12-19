"""Run prepare and verify on opposite sides of a worker replacement."""
import argparse
import io
import json
import secrets
import time
import uuid
import zipfile
from pathlib import Path

import httpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["prepare", "verify"])
    parser.add_argument("state", type=Path, help="Private temporary file for disposable test credentials")
    parser.add_argument("--base", default="http://localhost:8000/api")
    parser.add_argument("--expect", choices=["excerpt", "model"], default="model")
    args = parser.parse_args()
    source = "def sales_tax(amount):\n    return amount * 0.2\n"
    with httpx.Client(base_url=args.base, timeout=120, headers={"X-RepoLens-External": "allow"}) as c:
        if args.phase == "prepare":
            state = {"email": f"pilot-{uuid.uuid4().hex}@example.com", "password": secrets.token_urlsafe(24)}
            c.post("/auth/signup", json=state).raise_for_status()
        else:
            state = json.loads(args.state.read_text())
        token = c.post("/auth/login", data={"username": state["email"], "password": state["password"]}).raise_for_status().json()
        c.headers["Authorization"] = "Bearer " + token["access_token"]
        if args.phase == "prepare":
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as archive:
                archive.writestr("fees.py", source)
            rid = c.post("/repos/upload-zip", files={"file": ("fees.zip", buf.getvalue())}).raise_for_status().json()["id"]
            deadline = time.monotonic() + 180
            while time.monotonic() < deadline:
                status = c.get(f"/repos/{rid}/status").raise_for_status().json()["status"]
                if status == "ready":
                    break
                assert status != "failed", "Indexing failed"
                time.sleep(1)
            else:
                raise TimeoutError("Indexing did not complete")
            sid = c.post(f"/chat/{rid}/sessions", json={}).raise_for_status().json()["id"]
            state.update(repo=rid, session=sid)
            with args.state.open("x") as output:
                args.state.chmod(0o600)
                json.dump(state, output)
        rid, sid = state["repo"], state["session"]
        route = f"/chat/sessions/{sid}"
        if args.phase == "verify":
            assert len(c.get(route + "/messages").raise_for_status().json()) == 2
        file = c.get(f"/repos/{rid}/file", params={"path": "fees.py"}).raise_for_status().json()
        assert file["content"] == source
        with c.stream("POST", route + "/stream", json={"query": "Explain what sales_tax returns."}) as response:
            response.raise_for_status()
            assert "text/event-stream" in response.headers["content-type"]
            events = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")]
        assert events[-1].get("origin") == args.expect, "Unexpected generation origin"
        citations = events[0]["citations"]
        assert any(x["file_path"] == "fees.py" and x["start_line"] == 1 and x["end_line"] == 2 for x in citations)
        print(args.phase, "passed: authenticated API, exact source, SSE", args.expect, "and citation")
        if args.phase == "verify":
            c.delete(f"/repos/{rid}").raise_for_status()
            args.state.unlink()


if __name__ == "__main__":
    main()
