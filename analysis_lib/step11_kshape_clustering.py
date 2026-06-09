"""
Step 11: K-Shape Temporal Clustering
======================================
Cluster pixel-level fitted time series trajectories to identify
disturbance-recovery patterns (e.g., "steep drop, slow recovery" vs
"gradual decline").

Adapted from:
  Regional-ecological-time-series-monitoring-based-on-LandTrendr
  (MIT, (c) 2024 zplzmzmpl) — 03api-cls.ipynb k-shape clustering

Uses tslearn.clustering.KShape (SBD distance) or fallback to
scipy k-means if tslearn unavailable.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

_T0 = time.time()

def _log(msg=""):
    print(f"  [{time.time()-_T0:6.0f}s] {msg}", flush=True)


def run_kshape_clustering(
    fitted_raster_path: str,
    output_dir: str,
    n_clusters: int | None = None,
    max_clusters: int = 8,
    max_samples: int = 5000,
    mask_raster_path: str | None = None,
    random_state: int = 42,
) -> dict:
    """
    Run K-Shape temporal clustering on fitted time series.

    Parameters
    ----------
    fitted_raster_path : str   Multi-band fitted GeoTIFF.
    output_dir : str           Output directory.
    n_clusters : int           Fixed k, or None for auto-detect via elbow.
    max_clusters : int         Max k for elbow method.
    max_samples : int          Max pixels for clustering (memory limit).
    mask_raster_path : str     Optional mask (e.g., disturbed pixels only).
    random_state : int         Random seed.

    Returns
    -------
    dict with keys: n_clusters, cluster_counts, csv_path, map_path, elbow_csv
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    # Extract trajectories
    try:
        from fitted_ts import extract_trajectories
        traj_data = extract_trajectories(fitted_raster_path, mask_raster_path, max_samples)
        if "error" in traj_data:
            return {"status": "error", "message": traj_data["error"]}

        trajectories = traj_data["trajectories"]
        n_years = traj_data["n_years"]
        _log(f"Loaded {len(trajectories)} trajectories × {n_years} years")
    except ImportError:
        return {"status": "error", "message": "fitted_ts module not available (rasterio required)"}

    if len(trajectories) < 10:
        return {"status": "error", "message": f"Too few valid pixels: {len(trajectories)}"}

    # Standardise each trajectory (z-score)
    traj_mean = trajectories.mean(axis=1, keepdims=True)
    traj_std = trajectories.std(axis=1, keepdims=True)
    traj_std[traj_std == 0] = 1
    trajectories_norm = (trajectories - traj_mean) / traj_std

    # Try KShape first, fall back to k-means
    kshape_available = False
    try:
        from tslearn.clustering import KShape
        kshape_available = True
    except ImportError:
        _log("tslearn not available, using scipy k-means fallback")

    # Determine optimal k via elbow method
    if n_clusters is None:
        n_clusters = _elbow_kmeans(trajectories_norm, max_clusters, random_state, out)
        _log(f"Elbow k = {n_clusters}")
    else:
        _log(f"Fixed k = {n_clusters}")

    # Cluster
    if kshape_available:
        _log(f"Running KShape (n={n_clusters})...")
        ks = KShape(n_clusters=n_clusters, random_state=random_state, n_init=3, max_iter=30)
        labels = ks.fit_predict(trajectories_norm)
        centers = ks.cluster_centers_
        method = "KShape (SBD distance)"
    else:
        _log(f"Running k-means (n={n_clusters})...")
        from scipy.cluster.vq import kmeans2
        centers, labels = kmeans2(trajectories_norm.astype(np.float64), n_clusters,
                                  iter=30, minit='points', seed=random_state)
        method = "k-means (Euclidean fallback)"

    # De-normalise cluster centers
    global_mean = trajectories.mean(axis=0)
    global_std = trajectories.std(axis=0)
    global_std[global_std == 0] = 1
    centers_original = centers * global_std + global_mean

    # Cluster statistics
    cluster_counts = [(int(labels == i).sum()) for i in range(n_clusters)]
    _log(f"Cluster sizes: {cluster_counts}")

    # Pattern classification per cluster
    pattern_labels = _classify_patterns(centers_original, n_clusters)

    # Save results
    results = []
    for i in range(n_clusters):
        results.append({
            "cluster": i,
            "count": int(cluster_counts[i]),
            "pct": round(float(cluster_counts[i]) / len(labels) * 100, 1),
            "pattern": pattern_labels.get(i, f"cluster_{i}"),
        })
    results_df = pd.DataFrame(results)
    csv_path = out / "kshape_clusters.csv"
    results_df.to_csv(csv_path, index=False, encoding="utf-8-sig")

    # Reconstruct cluster map if we have height/width
    map_path = None
    h, w = traj_data.get("height"), traj_data.get("width")
    if h and w and len(labels) <= h * w:
        try:
            import rasterio
            from rasterio.transform import from_origin

            # Create cluster label map
            full_labels = np.full((h * w,), -1, dtype=np.int16)
            coords = traj_data["coords"]
            for idx, (r, c) in enumerate(coords):
                if idx < len(labels):
                    full_labels[r * w + c] = labels[idx]
            label_map = full_labels.reshape(h, w)

            map_path = out / "kshape_cluster_map.tif"
            with rasterio.open(fitted_raster_path) as src:
                profile = src.profile.copy()
                profile.update(dtype='int16', count=1, nodata=-1)
                with rasterio.open(map_path, 'w', **profile) as dst:
                    dst.write(label_map.astype(np.int16), 1)
            _log(f"Cluster map saved: {map_path}")
        except Exception as e:
            _log(f"Map output skipped: {e}")

    summary = (f"{method}: {n_clusters} clusters, "
               f"top: {results_df.sort_values('count',ascending=False).iloc[0].to_dict()}")

    return {
        "status": "ok",
        "summary": summary,
        "method": method,
        "n_clusters": int(n_clusters),
        "cluster_counts": cluster_counts,
        "csv_path": str(csv_path),
        "map_path": str(map_path) if map_path else None,
        "patterns": pattern_labels,
    }


def _elbow_kmeans(data, max_k, seed, out_dir):
    """Determine optimal k using elbow method (inertia vs k)."""
    from scipy.cluster.vq import kmeans2
    inertias = []
    ks = range(2, min(max_k + 1, len(data) // 10 + 2))
    for k in ks:
        centroids, labels = kmeans2(data.astype(np.float64), k,
                                     iter=20, minit='points', seed=seed)
        inertia = np.sum((data - centroids[labels]) ** 2)
        inertias.append(inertia)

    # Simple elbow: largest drop-off in improvement
    if len(inertias) >= 3:
        deltas = np.diff(inertias)
        deltas2 = np.diff(deltas)
        best_idx = np.argmax(deltas2) + 2  # +2 because of double diff
    else:
        best_idx = 0

    k = ks[min(best_idx, len(ks) - 1)]

    # Save elbow data
    elbow_df = pd.DataFrame({"k": list(ks), "inertia": inertias})
    elbow_df.to_csv(Path(out_dir) / "kshape_elbow.csv", index=False, encoding="utf-8-sig")

    return k


def _classify_patterns(centers, n_clusters):
    """Auto-label clusters based on temporal pattern shapes."""
    patterns = {}
    for i in range(n_clusters):
        c = centers[i]
        if len(c) < 5:
            patterns[i] = f"cluster_{i}"
            continue

        first_half = c[:len(c)//2].mean()
        second_half = c[len(c)//2:].mean()
        overall_slope = (c[-1] - c[0]) / len(c)
        half_slope = (c[-1] - c[len(c)//2]) / (len(c) // 2)
        volatility = np.std(np.diff(c))

        if overall_slope < -0.02 and half_slope > 0.01:
            patterns[i] = "drop_recovery"
        elif overall_slope < -0.02:
            patterns[i] = "continuous_decline"
        elif overall_slope > 0.02:
            patterns[i] = "continuous_gain"
        elif volatility > 0.05:
            patterns[i] = "fluctuating"
        else:
            patterns[i] = "stable"
    return patterns
