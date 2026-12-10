"""Offline sentence retrieval with the bundled all-MiniLM-L6-v2 encoder."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import zipfile

try:
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
except ImportError as exc:
    raise ImportError(
        "The search engine requires NumPy, ONNX Runtime, and tokenizers. "
        "Run 'python -m pip install -r requirements.txt' in your virtual environment."
    ) from exc


MODEL_DIR = Path(__file__).resolve().parent / "models" / "minilm"
VECTOR_CACHE = MODEL_DIR / "documents.npz"
MODEL_HASHES = {
    "model.onnx": "4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}
BATCH_SIZE = 8
DIMENSIONS = 384
MAX_TOKENS = 256


class SentenceIndex:
    def __init__(self, documents):
        for name, expected in MODEL_HASHES.items():
            actual = hashlib.sha256((MODEL_DIR / name).read_bytes()).hexdigest()
            if actual != expected:
                raise ValueError(f"The bundled MiniLM asset differs from its pinned version: {name}")

        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        ort.disable_telemetry_events()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        self.session = ort.InferenceSession(
            str(MODEL_DIR / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.tokenizer_lock = threading.Lock()

        self.vectors, self.fingerprint, self.used_cache = self.load_vectors(documents, VECTOR_CACHE)

    def load_vectors(self, documents, path):
        settings = [MODEL_HASHES, MAX_TOKENS, BATCH_SIZE, "masked-mean-l2-v1", documents]
        fingerprint = hashlib.sha256(
            json.dumps(settings, ensure_ascii=False, separators=(",", ":")).encode()
        ).hexdigest()
        vectors = self._read_cache(path, fingerprint, len(documents))
        if vectors is not None:
            return vectors, fingerprint, True
        vectors = np.empty((len(documents), DIMENSIONS), dtype=np.float32)
        for start in range(0, len(documents), BATCH_SIZE):
            texts = documents[start : start + BATCH_SIZE]
            vectors[start : start + len(texts)] = self.encode(texts)
        return vectors, fingerprint, False

    @staticmethod
    def _read_cache(path, fingerprint, document_count):
        if not path.is_file():
            return None
        try:
            with np.load(path, allow_pickle=False) as saved:
                if saved["fingerprint"].item() == fingerprint:
                    vectors = saved["vectors"]
                    if (vectors.shape == (document_count, DIMENSIONS)
                            and vectors.dtype == np.float32 and np.isfinite(vectors).all()):
                        return vectors
        except (KeyError, OSError, ValueError, EOFError, zipfile.BadZipFile):
            pass
        return None

    def save_cache(self):
        save_vectors(VECTOR_CACHE, self.fingerprint, self.vectors)

    def encode(self, texts):
        with self.tokenizer_lock:
            encoded = self.tokenizer.encode_batch(texts)
        inputs = {
            "input_ids": np.asarray([row.ids for row in encoded], dtype=np.int64),
            "attention_mask": np.asarray([row.attention_mask for row in encoded], dtype=np.int64),
            "token_type_ids": np.asarray([row.type_ids for row in encoded], dtype=np.int64),
        }
        hidden = self.session.run(None, inputs)[0]
        mask = inputs["attention_mask"][:, :, None].astype(np.float32)
        means = (hidden * mask).sum(axis=1) / np.maximum(mask.sum(axis=1), 1)
        return means / np.maximum(np.linalg.norm(means, axis=1, keepdims=True), 1e-12)

    def scores(self, query):
        return self.vectors @ self.encode([query])[0]


def save_vectors(path, fingerprint, vectors):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary_path = Path(stream.name)
    try:
        with temporary_path.open("wb") as stream:
            np.savez_compressed(stream, fingerprint=fingerprint, vectors=vectors)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)
