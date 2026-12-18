"""Exercise live generation on two public libraries. Only loopback APIs are supported."""
import argparse
import json
import re
import secrets
import time
import uuid

import httpx


PROJECTS = {
    "pallets/markupsafe": ("escape", "src/markupsafe/__init__.py"),
    "pallets/itsdangerous": ("Signer.sign", "src/itsdangerous/signer.py"),
}


def check_groq_stream(client, repo, question):
    session = client.post(f"/chat/{repo}/sessions", json={}).raise_for_status().json()["id"]
    with client.stream("POST", f"/chat/sessions/{session}/stream", json={"query": question}) as response:
        response.raise_for_status()
        assert "text/event-stream" in response.headers["content-type"]
        events = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")]
    assert events[0]["type"] == "citations" and events[-1]["type"] == "done"
    origin = events[-1].get("origin", "no evidence")
    parts = [event["content"] for event in events if event["type"] == "token"]
    answer = "".join(parts)
    print(question, origin, len(parts), ascii(answer), flush=True)
    assert origin != "provider_error", "Groq transport failed"
    citations = events[0]["citations"]
    for citation in citations:
        source = client.get(f"/repos/{repo}/file", params={"path": citation["file_path"]}).raise_for_status().json()["content"]
        lines = source.splitlines()
        first, last = citation["start_line"], citation["end_line"]
        assert 1 <= first <= last <= len(lines)
        snippet = citation["snippet"]
        if len(snippet) == 253 and snippet.endswith("..."):
            snippet = snippet[:-3]
        assert snippet.strip() in "\n".join(lines[first - 1:last]), citation["file_path"]
    if origin == "model":
        refs = re.findall(r"\[([^\]\n]+):L(\d+)-L(\d+)\]", answer)
        assert refs and "Generated with Groq" in answer
        for path, start, end in refs:
            assert any(c["file_path"] == path and c["start_line"] <= int(start) <= int(end) <= c["end_line"] for c in citations)
    return origin


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8012/api")
    parser.add_argument("--smoke", action="store_true", help="Run a paced Groq check on a subset of questions")
    args = parser.parse_args()
    if httpx.URL(args.base).host not in {"localhost", "127.0.0.1"}:
        parser.error("Choose a disposable local API")
    with httpx.Client(base_url=args.base, timeout=300) as client:
        account = client.post("/auth/signup", json={"email": f"model-{uuid.uuid4().hex}@example.com",
                              "password": secrets.token_urlsafe(24)}).raise_for_status().json()
        client.headers.update({"Authorization": "Bearer " + account["access_token"], "X-RepoLens-External": "allow"})
        for project, (symbol, expected) in PROJECTS.items():
            repository = client.post("/repos/index-github", json={"github_url": "https://github.com/" + project}).raise_for_status().json()
            root = "/repos/" + repository["id"]
            deadline = time.monotonic() + 360
            while time.monotonic() < deadline:
                status = client.get(root + "/status").raise_for_status().json()
                if status["status"] == "ready":
                    break
                if status["status"] == "failed":
                    raise RuntimeError(status["error_message"])
                time.sleep(1)
            else:
                raise TimeoutError("Indexing timed out")
            questions = [
                "What does this repository do?", "Explain the complete architecture.",
                "Explain the authentication mechanism if present.",
                f"Trace the execution flow through {symbol}.", f"Explain the function {symbol}.",
                "Identify the dependencies declared by this project.", "How do I install and run the project?",
                f"Identify potential bugs in {symbol} supported by the retrieved code.",
                "What was the maintainer's exact electricity bill last month?",
            ]
            if args.smoke:
                selected = {
                    "pallets/markupsafe": [questions[0], "Explain the escape function and trace the execution flow.", questions[1], "Identify dependencies.", "Explain how to run the project."],
                    "pallets/itsdangerous": ["Explain what Signer.sign does.", questions[2], "Identify potential bugs.", "Which private cloud billing account pays its bills?"],
                }
                try:
                    origins = []
                    for query in selected[project]:
                        origins.append(check_groq_stream(client, repository["id"], query))
                        time.sleep(12)
                    assert "model" in origins, f"No verified Groq answer for {project}"
                finally:
                    client.delete(root).raise_for_status()
                continue
            session = client.post(f"/chat/{repository['id']}/sessions", json={}).raise_for_status().json()["id"]
            for question in questions:
                start = time.monotonic()
                with client.stream("POST", f"/chat/sessions/{session}/stream", json={"query": question}) as response:
                    response.raise_for_status()
                    events = [json.loads(line[6:]) for line in response.iter_lines() if line.startswith("data: ")]
                assert events[-1]["type"] == "done"
                answer = "".join(e["content"] for e in events if e["type"] == "token")
                citations = events[0]["citations"]
                for citation in citations:
                    source = client.get(root + "/file", params={"path": citation["file_path"]}).raise_for_status().json()
                    assert 1 <= citation["start_line"] <= citation["end_line"] <= source["line_count"]
                print(json.dumps({"project":project, "question":question, "origin":events[-1].get("origin","no_evidence"),
                                  "seconds":round(time.monotonic()-start, 2), "answer":answer,
                                  "events":len(events), "files":[c["file_path"] for c in citations]}), flush=True)
            run = client.post(root + "/eval/run", json={"test_cases":[{"query":questions[4], "expected_files":[expected]}]}).raise_for_status().json()
            print(json.dumps({"project":project, "benchmark":{k:run[k] for k in ("precision_at_5","mrr_score","avg_latency_ms","results")}}),flush=True)
            client.delete(root).raise_for_status()


if __name__ == "__main__":
    main()
