import zipfile

import pytest

from app.services.git_service import GitService
from app.services.parser_service import ParserService
from app.services.bm25_service import BM25Service


def test_unicode_symbol_source():
    source = "# café λ\ndef double(value):\n    return value * 2\n"
    chunk = next(c for c in ParserService.chunk_file("math.py", source, "math.py") if c["symbol_name"] == "double")
    assert chunk["content"] == "\n".join(source.splitlines()[1:])
    assert (chunk["start_line"], chunk["end_line"]) == (2, 3)


def test_public_git_url_validation():
    assert GitService.normalize_github_url("git@github.com:org/example.git") == ("https://github.com/org/example", "main")
    with pytest.raises(ValueError):
        GitService.normalize_github_url("https://example.org/project")


def test_archive_member_limit(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.git_service.MAX_MEMBERS", 1)
    path = tmp_path / "two.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("a.py", "a = 1")
        archive.writestr("b.py", "b = 2")
    assert not GitService.extract_zip(path, tmp_path / "source")[0]
    assert not (tmp_path / "source").exists()


def test_empty_sparse_corpus():
    BM25Service.index_chunks("empty", [{"content": "{}"}])
    assert BM25Service.search("empty", "hello") == []


def test_generated_citations_must_match_source():
    from app.services.rag_service import has_valid_citations
    chunks = [{"file_path": "main.py", "start_line": 2, "end_line": 8}]
    assert has_valid_citations("See [main.py:L3-L6].", chunks)
    assert not has_valid_citations("See [main.py:L1-L6].", chunks)
    assert not has_valid_citations("See [missing.py:L3-L6].", chunks)
    assert not has_valid_citations("Unsupported paragraph.", chunks)


def test_exception_behaviour_requires_cause_in_cited_lines():
    from app.services.rag_service import supported_exception_claims

    evidence = [{"file_path": "exc.py", "start_line": 8, "end_line": 9,
                 "content": "Invalid signatures raise BadSignature.\nInvalid payloads raise BadPayload."}]
    assert not supported_exception_claims("Invalid signatures raise BadPayload. [exc.py:L8-L9]", evidence)
    assert not supported_exception_claims("Invalid signatures raise BadSignature. [exc.py:L9-L9]", evidence)
    assert supported_exception_claims("Invalid signatures raise BadSignature. [exc.py:L8-L8]", evidence)
    assert supported_exception_claims("The signer returns bytes. [exc.py:L8-L8]", evidence)
