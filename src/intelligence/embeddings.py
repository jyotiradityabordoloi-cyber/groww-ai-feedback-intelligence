"""Sentence embeddings with an on-disk cache.

Backends:
- sentence-transformers (default when installed; all-MiniLM-L6-v2, ~90 MB, CPU friendly)
- tfidf: TF-IDF + truncated SVD; used when sentence-transformers is unavailable
  or explicitly requested (tests use it so they never download a model).
The backend actually used is reported so the UI can show it.
"""
from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np

from src.utils.logging import get_logger
from src.utils.text_utils import short_hash

log = get_logger(__name__)

_MODEL_CACHE: dict[str, object] = {}


class Embedder:
    def __init__(self, backend: str = "auto", model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
                 cache_dir: Path | None = None):
        self.requested_backend = backend
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.backend_used: str | None = None

    # -------------------------------------------------------------- caching
    def _cache_path(self) -> Path | None:
        if self.cache_dir is None:
            return None
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        return self.cache_dir / f"embeddings_{short_hash(self.model_name, 10)}.pkl"

    def _load_cache(self) -> dict[str, np.ndarray]:
        path = self._cache_path()
        if path and path.exists():
            try:
                with path.open("rb") as fh:
                    return pickle.load(fh)
            except Exception:  # corrupt cache: rebuild
                return {}
        return {}

    def _save_cache(self, cache: dict[str, np.ndarray]) -> None:
        path = self._cache_path()
        if path:
            with path.open("wb") as fh:
                pickle.dump(cache, fh)

    # ------------------------------------------------------------- backends
    def _st_model(self):
        if self.model_name not in _MODEL_CACHE:
            from sentence_transformers import SentenceTransformer

            _MODEL_CACHE[self.model_name] = SentenceTransformer(self.model_name, device="cpu")
        return _MODEL_CACHE[self.model_name]

    def _encode_st(self, texts: list[str]) -> np.ndarray:
        cache = self._load_cache()
        keys = [short_hash(t, 20) for t in texts]
        missing = [(k, t) for k, t in zip(keys, texts) if k not in cache]
        if missing:
            model = self._st_model()
            vecs = model.encode([t for _, t in missing], batch_size=64, show_progress_bar=False,
                                normalize_embeddings=True)
            for (k, _), v in zip(missing, vecs):
                cache[k] = np.asarray(v, dtype=np.float32)
            self._save_cache(cache)
        return np.vstack([cache[k] for k in keys])

    @staticmethod
    def _encode_tfidf(texts: list[str]) -> np.ndarray:
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.preprocessing import normalize

        vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, sublinear_tf=True)
        X = vec.fit_transform(texts)
        n_comp = min(100, X.shape[1] - 1, X.shape[0] - 1)
        if n_comp >= 2:
            X = TruncatedSVD(n_components=n_comp, random_state=42).fit_transform(X)
        else:
            X = X.toarray()
        return normalize(np.asarray(X, dtype=np.float32))

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 0), dtype=np.float32)
        if self.requested_backend in ("auto", "sentence-transformers"):
            try:
                out = self._encode_st(texts)
                self.backend_used = f"sentence-transformers:{self.model_name}"
                return out
            except Exception as exc:
                if self.requested_backend == "sentence-transformers":
                    raise
                log.warning("sentence-transformers unavailable (%s); falling back to TF-IDF", exc)
        self.backend_used = "tfidf-svd"
        return self._encode_tfidf(texts)
