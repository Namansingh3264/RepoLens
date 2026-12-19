"""Pinned CPU embedding runtime used by the free cloud worker."""
import shutil
import urllib.request
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer


def download_weights(directory):
    directory.mkdir(parents=True, exist_ok=True)
    revision = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    base = f"https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/{revision}"
    for name in ("tokenizer.json", "onnx/model_quint8_avx2.onnx"):
        dest = directory / Path(name).name
        with urllib.request.urlopen(f"{base}/{name}", timeout=90) as response, dest.open("wb") as out:
            shutil.copyfileobj(response, out, 65536)


class OnnxMiniLM:
    def __init__(self, directory):
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.pad_id = self.tokenizer.token_to_id("[PAD]")
        self.tokenizer.enable_truncation(max_length=256)
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.model = ort.InferenceSession(str(directory / "model_quint8_avx2.onnx"), options,
                                          providers=["CPUExecutionProvider"])

    def encode(self, texts, **kwargs):
        encoded = self.tokenizer.encode_batch(texts)
        order = sorted(range(len(encoded)), key=lambda i: len(encoded[i].ids), reverse=True)
        vectors = np.empty((len(texts), 384), dtype=np.float32)
        cursor = 0
        while cursor < len(order):
            width = len(encoded[order[cursor]].ids)
            # Bound activation memory to the old 4 x 256-token budget.
            batch = order[cursor:cursor + min(12, 1024 // width)]
            cursor += len(batch)
            ids = np.full((len(batch), width), self.pad_id, dtype=np.int64)
            mask = np.zeros_like(ids)
            for row, pos in enumerate(batch):
                tokens = encoded[pos].ids
                ids[row, :len(tokens)] = tokens
                mask[row, :len(tokens)] = 1
            tokens = self.model.run(None, {"input_ids": ids, "attention_mask": mask,
                                           "token_type_ids": np.zeros_like(ids)})[0]
            pooled = np.einsum("bth,bt->bh", tokens, mask.astype(np.float32))
            vectors[batch] = pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
        return vectors
