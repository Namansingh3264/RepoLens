"""Isolated Docker capacity probe. Reads no credentials and needs no published ports."""
import gzip
import json
import tempfile
from pathlib import Path

from app.onnx_minilm import OnnxMiniLM, download_weights

import main  # Load the same application modules as the API worker.
from app.services.bm25_service import BM25Service
from app.services.rag_service import RAGService
from app.services.vector_service import VectorService


def run():
    if Path("/sys/fs/cgroup/memory.max").read_text().strip() != str(512 * 1024**2):
        raise RuntimeError("Run in the disposable 512 MiB container described in DEVELOPMENT_PROGRESS.md")
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        service = VectorService()
        download_weights(folder)
        VectorService._embedder = OnnxMiniLM(folder)
        repo = "capacity_probe"
        chunks = []
        for i in range(1500):
            symbol = "sales_tax" if i == 98 else f"parse_record_{i}"
            source = f"def {symbol}(amount):\n" + "    amount = max(0, amount)\n" * 30 + "    return amount\n"
            chunks.append({"file_path": f"module_{i // 3}.py", "start_line": 1 + i % 3 * 32,
                           "end_line": 32 + i % 3 * 32, "content": source, "language": "python"})
        service.index_chunks(repo, chunks)
        BM25Service.index_chunks(repo, chunks)
        query = "sales_tax"
        before = RAGService().hybrid_search(repo, query)
        assert any(row["file_path"] == "module_32.py" for row in before)
        name = service.get_collection_name(repo)
        coll = service._client.get_collection(name)
        metadata = coll.metadata
        archive = folder / "logical-index.jsonl.gz"
        with gzip.open(archive, "wt") as out:
            for offset in range(0, coll.count(), 50):
                batch = coll.get(limit=50, offset=offset, include=["metadatas", "embeddings", "documents"])
                out.write(json.dumps({k: batch[k] for k in ("ids", "documents", "embeddings", "metadatas")}) + "\n")
        service.delete_collection(repo)
        BM25Service.delete_index(repo)
        restored = service._client.create_collection(name, metadata=metadata)
        with gzip.open(archive, "rt") as src:
            for line in src:
                restored.add(**json.loads(line))
        after = RAGService().hybrid_search(repo, query)
        assert restored.count() == 1500 and any(row["file_path"] == "module_32.py" for row in after)
        print("restored rows", restored.count(), "archive bytes", archive.stat().st_size,
              "peak MiB", int(Path("/sys/fs/cgroup/memory.peak").read_text()) / 1024**2)


if __name__ == "__main__":
    run()
