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
