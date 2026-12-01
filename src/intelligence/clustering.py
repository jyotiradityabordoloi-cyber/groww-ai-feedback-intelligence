"""Semantic clustering into at most MAX_THEMES themes.

- k is chosen by silhouette score over 2..MAX_THEMES (bounded by dataset size).
- Reviews weakly related to their centroid are left unassigned (label -1)
  rather than forced into a theme.
- Clusters smaller than MIN_THEME_SIZE are dissolved into "unassigned".
- Datasets below MIN_REVIEWS_FOR_CLUSTERING return no clusters, with a reason.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from config import constants as C


@dataclass
class ClusteringResult:
    labels: np.ndarray  # -1 = unassigned
    k: int
    method: str
    silhouette: float | None
    centroids: dict[int, np.ndarray] = field(default_factory=dict)
    similarity: np.ndarray | None = None  # similarity of each point to its centroid
    note: str = ""


def _fit(X: np.ndarray, k: int, method: str) -> np.ndarray:
    if method == "agglomerative":
        from sklearn.cluster import AgglomerativeClustering

        return AgglomerativeClustering(n_clusters=k, metric="cosine", linkage="average").fit_predict(X)
    from sklearn.cluster import KMeans

    return KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(X)


def cluster_embeddings(
    X: np.ndarray,
    max_clusters: int = C.MAX_THEMES,
    method: str = "kmeans",
    min_size: int = C.MIN_THEME_SIZE,
    outlier_threshold: float = C.OUTLIER_SIMILARITY_THRESHOLD,
) -> ClusteringResult:
    max_clusters = min(max_clusters, C.MAX_THEMES)
    n = X.shape[0]
    if n < C.MIN_REVIEWS_FOR_CLUSTERING:
        return ClusteringResult(
            labels=np.full(n, -1), k=0, method=method, silhouette=None,
            note=f"Only {n} informative reviews; at least {C.MIN_REVIEWS_FOR_CLUSTERING} are needed to form themes.",
        )

    from sklearn.metrics import silhouette_score

    k_max = max(2, min(max_clusters, n // min_size))
    # The report needs three themes, so start at 3 when the data can support it;
    # silhouette otherwise tends to pick k=2 on noisy short-text data.
    k_min = 3 if k_max >= 3 and n >= 6 * min_size else 2
    best = None
    for k in range(k_min, k_max + 1):
        labels = _fit(X, k, method)
        if len(set(labels)) < 2:
            continue
        try:
            score = float(silhouette_score(X, labels, metric="cosine"))
        except ValueError:
            continue
        # Tiny preference for more themes when scores are near-identical.
        if best is None or score > best[0] + 0.005:
            best = (score, k, labels)
    if best is None:
        return ClusteringResult(labels=np.full(n, -1), k=0, method=method, silhouette=None,
                                note="Reviews could not be separated into distinct themes.")
    score, k, labels = best
    labels = labels.copy()

    centroids: dict[int, np.ndarray] = {}
    sim = np.zeros(n, dtype=np.float32)
    for c in sorted(set(labels)):
        idx = np.where(labels == c)[0]
        centroid = X[idx].mean(axis=0)
        norm = np.linalg.norm(centroid) or 1.0
        centroid = centroid / norm
        s = X[idx] @ centroid / (np.linalg.norm(X[idx], axis=1) + 1e-9)
        sim[idx] = s
        labels[idx[s < outlier_threshold]] = -1

    # Dissolve clusters that are too small after outlier removal and re-index 0..k-1.
    final = np.full(n, -1)
    new_id = 0
    for c in sorted(set(labels) - {-1}):
        idx = np.where(labels == c)[0]
        if len(idx) < min_size:
            continue
        final[idx] = new_id
        centroid = X[idx].mean(axis=0)
        centroids[new_id] = centroid / (np.linalg.norm(centroid) or 1.0)
        new_id += 1

    return ClusteringResult(
        labels=final, k=new_id, method=method, silhouette=round(score, 4), centroids=centroids,
        similarity=sim,
        note=f"{int((final == -1).sum())} reviews left unassigned (weak fit or tiny cluster).",
    )
