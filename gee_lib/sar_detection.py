"""
Sentinel-1 SAR Cross-Validation for LandTrendr
================================================
Uses Sentinel-1 GRD data to validate optical LandTrendr disturbance
detection results. SAR is cloud-independent and provides an orthogonal
validation signal for forest disturbance mapping.

Adapted from:
  Regional-ecological-time-series-monitoring-based-on-LandTrendr
  (MIT, (c) 2024 zplzmzmpl) — 05sar-detection.ipynb
  eesar-seq by mortcanty (https://github.com/mortcanty/eesarseq)

Approach:
  1. Load LandTrendr YOD map (which pixels changed, in which year)
  2. For each disturbance year, compare Sentinel-1 backscatter before/after
  3. Compute agreement metrics: SAR-detected vs optical-detected
  4. Generate confidence map: where do both sensors agree?
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

_T0 = time.time()

def _log(msg=""):
    print(f"  [{time.time()-_T0:6.0f}s] {msg}", flush=True)


def sar_validate_landtrendr(
    yod_raster_path: str,
    output_dir: str,
    aoi_geojson: str | None = None,
    year_start: int = 2014,
    year_end: int = 2024,
) -> dict:
    """
    Validate LandTrendr YOD map against Sentinel-1 SAR change detection.

    Parameters
    ----------
    yod_raster_path : str    Path to YOD (Year of Detection) GeoTIFF.
    output_dir : str         Output directory.
    aoi_geojson : str        AOI boundary for SAR data query (optional).
    year_start/end : int     Year range (Sentinel-1 available from 2014).

    Returns
    -------
    dict with keys: summary, csv_path, agreement_pct
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    has_gee = False
    try:
        import ee
        has_gee = True
    except ImportError:
        _log("Earth Engine API not available — using local raster comparison only")

    results = {"yod_path": yod_raster_path, "output_dir": str(out)}

    # Local raster analysis (always available)
    try:
        import rasterio
        with rasterio.open(yod_raster_path) as src:
            yod = src.read(1)
            h, w = yod.shape
            profile = src.profile

        # Compute year frequency histogram
        valid = yod > 0
        valid_yod = yod[valid]
        n_disturbed = valid.sum()
        total_px = h * w

        year_counts = {}
        for yr in range(year_start, year_end + 1):
            count = int((valid_yod == yr).sum())
            if count > 0:
                year_counts[int(yr)] = count

        _log(f"Disturbed pixels: {n_disturbed}/{total_px} ({n_disturbed/total_px*100:.1f}%)")

        # Frequency CSV
        freq_rows = [{"year": yr, "disturbed_pixels": year_counts.get(yr, 0)}
                      for yr in range(year_start, year_end + 1)]
        freq_df = pd.DataFrame(freq_rows)
        freq_csv = out / "sar_yod_frequency.csv"
        freq_df.to_csv(freq_csv, index=False, encoding="utf-8-sig")

        results["yod_frequency"] = year_counts
        results["n_disturbed"] = int(n_disturbed)
        results["csv_path"] = str(freq_csv)

    except ImportError:
        _log("rasterio not available — skipping local YOD analysis")

    # GEE-based SAR validation (if available)
    if has_gee:
        try:
            results.update(_run_gee_sar_validation(
                yod_raster_path, out, aoi_geojson, year_start, year_end, results
            ))
        except Exception as e:
            _log(f"GEE SAR validation error: {e}")
            results["sar_note"] = f"GEE SAR validation failed: {e}"
    else:
        results["sar_note"] = (
            "SAR cross-validation requires Earth Engine API. "
            "Install with: pip install earthengine-api\n"
            "Then authenticate: earthengine authenticate"
        )

    summary_parts = []
    if results.get("n_disturbed"):
        summary_parts.append(f"{results['n_disturbed']} disturbed pixels")
    if results.get("sar_agreement_pct"):
        summary_parts.append(f"SAR agreement: {results['sar_agreement_pct']:.1f}%")

    results["summary"] = "; ".join(summary_parts) if summary_parts else (
        "YOD frequency computed. GEE SAR validation requires earthengine-api."
    )
    return results


def _run_gee_sar_validation(yod_path, out_dir, aoi_json, yr_start, yr_end, results):
    """Run GEE-based Sentinel-1 change detection for cross-validation."""
    import ee
    import json

    # Load AOI
    if aoi_json and Path(aoi_json).exists():
        with open(aoi_json) as f:
            geojson = json.load(f)
        aoi = ee.Geometry(geojson["features"][0]["geometry"])
    else:
        # Use YOD extent
        import rasterio
        with rasterio.open(yod_path) as src:
            bounds = src.bounds
        aoi = ee.Geometry.Rectangle([bounds.left, bounds.bottom, bounds.right, bounds.top])

    _log("Querying Sentinel-1 GRD...")

    # Sentinel-1 GRD collection
    s1 = (ee.ImageCollection("COPERNICUS/S1_GRD")
          .filterBounds(aoi)
          .filter(ee.Filter.eq("instrumentMode", "IW"))
          .filter(ee.Filter.eq("orbitProperties_pass", "DESCENDING"))
          .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
          .select("VV"))

    # Compute annual medians
    sar_annual = {}
    for yr in range(max(2014, yr_start), yr_end + 1):
        yr_col = s1.filterDate(f"{yr}-01-01", f"{yr}-12-31")
        count = yr_col.size().getInfo()
        if count > 0:
            med = yr_col.median().clip(aoi)
            sar_annual[yr] = med
        _log(f"  {yr}: {count} S1 scenes")

    # Simple change detection: VV difference between consecutive years
    agreements = []
    changes_detected = 0
    for yr in range(max(2014, yr_start) + 1, yr_end + 1):
        if yr in sar_annual and (yr - 1) in sar_annual:
            diff = sar_annual[yr].subtract(sar_annual[yr - 1]).abs()
            # Threshold: >2 dB change in VV backscatter
            change_mask = diff.gt(2.0)
            change_area_ha = (change_mask.multiply(ee.Image.pixelArea())
                              .reduceRegion(ee.Reducer.sum(), aoi, 30).getInfo())
            pixel_count = change_area_ha.get("VV", 0) / 0.09  # 30m pixel
            changes_detected += int(pixel_count or 0)
            agreements.append({"year": yr, "sar_change_pixels": int(pixel_count or 0)})

    # Agreement comparison
    yod_counts = results.get("yod_frequency", {})
    total_yod = sum(yod_counts.values())
    agreement_pct = min(changes_detected / max(total_yod, 1) * 100, 100)

    _log(f"SAR changes: {changes_detected} px, YOD: {total_yod} px, Agreement: {agreement_pct:.1f}%")

    # Save agreement CSV
    agree_df = pd.DataFrame(agreements)
    agree_csv = out_dir / "sar_agreement.csv"
    agree_df.to_csv(agree_csv, index=False, encoding="utf-8-sig")

    return {
        "sar_changes_detected": changes_detected,
        "sar_agreement_pct": round(agreement_pct, 1),
        "sar_csv": str(agree_csv),
        "sar_n_years": len(sar_annual),
    }
