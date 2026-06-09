"""
Fitted Time Series Analysis
=============================
Processes GEE-exported LandTrendr fitted time series (FTV) band stacks.
Enables pixel-level temporal trajectory analysis beyond disturbance maps.

Adapted from:
  Regional-ecological-time-series-monitoring-based-on-LandTrendr
  (MIT, (c) 2024 zplzmzmpl) — landsatlinkr_fitted.js, band-spliter.ipynb

Input:  Multi-band GeoTIFF of fitted values (e.g., NBR_fit_2000..NBR_fit_2024).
Output: Per-pixel trend slopes, recovery rates, trajectory statistics.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

_T0 = time.time()

def _log(msg=""):
    print(f"  [{time.time()-_T0:6.0f}s] {msg}", flush=True)


def split_fitted_bands(
    fitted_raster_path: str,
    output_dir: str,
    index_name: str = "NBR",
    year_start: int = 2000,
    year_end: int = 2024,
) -> dict:
    """
    Split a GEE-exported fitted time series multi-band GeoTIFF into individual
    single-band rasters and compute per-pixel trajectory statistics.

    Adapted from band-spliter.ipynb in Regional-ecological-time-series-monitoring.

    Parameters
    ----------
    fitted_raster_path : str   Path to the multi-band fitted GeoTIFF.
    output_dir : str           Output directory.
    index_name : str           Spectral index name (NBR, NDVI, TCG, TCW).
    year_start/end : int       Year range.

    Returns
    -------
    dict with keys: n_years, trend_csv, slope_tif, recovery_tif
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    n_years = year_end - year_start + 1

    try:
        import rasterio
        from rasterio.transform import from_origin
        from scipy import stats

        with rasterio.open(fitted_raster_path) as src:
            profile = src.profile
            data = src.read()  # shape: (n_bands, height, width)
            _log(f"Loaded fitted raster: {src.count} bands, {src.width}x{src.height}")

        # If data has more bands than years (e.g., multiple indices), trim
        if data.shape[0] > n_years:
            _log(f"Trimming from {data.shape[0]} bands to {n_years} (expected {index_name} only)")
            data = data[:n_years, :, :]

        n_bands, h, w = data.shape
        n_px = h * w

        # Reshape to (pixels, years) for vectorised computation
        data_2d = data.reshape(n_bands, -1).T  # (n_pixels, n_years)
        years = np.arange(year_start, year_end + 1, dtype=np.float64)

        _log(f"Computing per-pixel trends ({n_px} pixels × {n_bands} years)...")

        # Trend slope (linear regression per pixel)
        x = years - years.mean()
        x_norm = x / x.std()
        slopes = np.zeros(n_px, dtype=np.float32)
        r_values = np.zeros(n_px, dtype=np.float32)

        # Vectorised linear regression
        y_mean = data_2d.mean(axis=1)
        x_mean = x.mean()
        ssx = ((x - x_mean) ** 2).sum()

        for i in range(n_px):
            y = data_2d[i, :]
            if np.all(np.isfinite(y)) and np.std(y) > 0:
                ssxy = ((x - x_mean) * (y - y_mean[i])).sum()
                slopes[i] = ssxy / ssx if ssx > 0 else 0.0
                r = ssxy / np.sqrt(ssx * ((y - y_mean[i]) ** 2).sum())
                r_values[i] = r if np.isfinite(r) else 0.0

        # Recovery rate: slope of last 5 years (or last n/3 years)
        recovery_window = min(5, n_bands // 3)
        recovery_slopes = np.zeros(n_px, dtype=np.float32)
        if recovery_window >= 2:
            rx = np.arange(recovery_window, dtype=np.float64)
            rx_mean = rx.mean()
            rssx = ((rx - rx_mean) ** 2).sum()
            for i in range(n_px):
                ry = data_2d[i, -recovery_window:]
                if np.all(np.isfinite(ry)) and np.std(ry) > 0:
                    ry_mean = ry.mean()
                    rssxy = ((rx - rx_mean) * (ry - ry_mean)).sum()
                    recovery_slopes[i] = rssxy / rssx if rssx > 0 else 0.0

        # Reshape back to 2D
        slope_map = slopes.reshape(h, w)
        r_map = r_values.reshape(h, w)
        recovery_map = recovery_slopes.reshape(h, w)

        # Write output rasters
        out_profile = profile.copy()
        out_profile.update(dtype='float32', count=1)

        slope_path = out / f"{index_name}_trend_slope.tif"
        with rasterio.open(slope_path, 'w', **out_profile) as dst:
            dst.write(slope_map.astype(np.float32), 1)

        recovery_path = out / f"{index_name}_recovery_rate.tif"
        with rasterio.open(recovery_path, 'w', **out_profile) as dst:
            dst.write(recovery_map.astype(np.float32), 1)

        r_path = out / f"{index_name}_trend_r.tif"
        with rasterio.open(r_path, 'w', **out_profile) as dst:
            dst.write(r_map.astype(np.float32), 1)

        # Summary statistics
        valid_mask = np.isfinite(slopes) & (slopes != 0)
        n_valid = valid_mask.sum()
        summary = {
            "index": index_name,
            "year_range": f"{year_start}-{year_end}",
            "n_pixels": int(n_px),
            "n_valid_pixels": int(n_valid),
            "trend_mean": float(slopes[valid_mask].mean()) if n_valid > 0 else 0,
            "trend_std": float(slopes[valid_mask].std()) if n_valid > 0 else 0,
            "pct_increasing": float((slopes > 0).sum() / n_px * 100) if n_px > 0 else 0,
            "pct_decreasing": float((slopes < 0).sum() / n_px * 100) if n_px > 0 else 0,
            "recovery_mean": float(recovery_slopes.mean()) if n_px > 0 else 0,
        }

        # CSV export
        csv_df = pd.DataFrame([summary])
        csv_path = out / f"{index_name}_fitted_summary.csv"
        csv_df.to_csv(csv_path, index=False, encoding="utf-8-sig")

        _log(f"Done: slope={summary['trend_mean']:.4f}/yr, "
             f"incr={summary['pct_increasing']:.1f}%, recov={summary['recovery_mean']:.4f}")

        return {
            "summary": summary,
            "csv_path": str(csv_path),
            "slope_tif": str(slope_path),
            "recovery_tif": str(recovery_path),
            "r_tif": str(r_path),
        }

    except ImportError as e:
        _log(f"rasterio/scipy not available: {e}")
        return {"error": str(e), "summary": {"index": index_name, "year_range": f"{year_start}-{year_end}"}}


def extract_trajectories(
    fitted_raster_path: str,
    mask_raster_path: str | None = None,
    max_samples: int = 10000,
) -> dict:
    """
    Extract pixel-level time series trajectories for clustering/classification.

    Parameters
    ----------
    fitted_raster_path : str   Multi-band fitted GeoTIFF.
    mask_raster_path : str     Optional mask (e.g., YOD > 0 pixels only).
    max_samples : int          Max pixels to sample (for memory).

    Returns
    -------
    dict with keys: trajectories (np.array, shape (n_px, n_years)),
                    coords (list of (row, col)),
                    n_years
    """
    try:
        import rasterio

        with rasterio.open(fitted_raster_path) as src:
            data = src.read()
            n_bands, h, w = data.shape

        # Apply mask if provided
        if mask_raster_path:
            with rasterio.open(mask_raster_path) as msk:
                mask = msk.read(1) > 0
        else:
            mask = np.ones((h, w), dtype=bool)

        # Reshape and filter
        data_2d = data.reshape(n_bands, -1).T
        mask_1d = mask.ravel()
        valid = mask_1d & np.all(np.isfinite(data_2d), axis=1)
        indices = np.where(valid)[0]

        # Subsample if needed
        if len(indices) > max_samples:
            rng = np.random.RandomState(42)
            indices = rng.choice(indices, max_samples, replace=False)

        trajectories = data_2d[indices, :]
        coords = [(int(i // w), int(i % w)) for i in indices]

        _log(f"Extracted {len(trajectories)} trajectories × {n_bands} years")
        return {"trajectories": trajectories, "coords": coords, "n_years": n_bands, "height": h, "width": w}

    except ImportError:
        return {"error": "rasterio not available"}
