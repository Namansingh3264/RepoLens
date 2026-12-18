"""Isolated Docker capacity probe. Reads no credentials and needs no published ports."""
import gzip
import json
import shutil
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

import main  # Load the same application modules as the API worker.
from app.services.bm25_service import BM25Service
from app.services.rag_service import RAGService
from app.services.vector_service import VectorService


class ProbeEmbedder:
    def __init__(self, directory):
        revision = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
        base = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{revision}"
        for name in ("tokenizer.json", "onnx/model_quint8_avx2.onnx"):
            dest = directory / Path(name).name
            with urllib.request.urlopen(f"{base}/{name}", timeout=90) as response, dest.open("wb") as out:
                shutil.copyfileobj(response, out, 65536)
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.enable_padding()
        self.tokenizer.enable_truncation(max_length=256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.model = ort.InferenceSession(str(directory / "model_quint8_avx2.onnx"), options,
                                          providers=["CPUExecutionProvider"])

    def encode(self, texts, **kwargs):
        vectors = []
        for i in range(0, len(texts), 4):
            batch = self.tokenizer.encode_batch(texts[i:i + 4])
            ids = np.asarray([seq.ids for seq in batch], dtype=np.int64)
            mask = np.asarray([seq.attention_mask for seq in batch], dtype=np.int64)
            tokens = self.model.run(None, {"input_ids": ids, "attention_mask": mask,
                                           "token_type_ids": np.zeros_like(ids)})[0]
            pooled = (tokens * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1)[:, None]
            vectors.extend(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
        return np.asarray(vectors, dtype=np.float32)


def run():
    if Path("/sys/fs/cgroup/memory.max").read_text().strip() != str(512 * 1024**2):
        raise RuntimeError("Run in the disposable 512 MiB container described in DEVELOPMENT_PROGRESS.md")
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        service = VectorService()
        VectorService._embedder = ProbeEmbedder(folder)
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
