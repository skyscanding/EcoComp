"""
Synthetic Data Generator — adapted from Skills/gwr-pipeline/_make_synthetic.py
==============================================================================
Generates a schema-faithful synthetic dataset mimicking the Dabaoshan mining
area, so the full eco_toolbox pipeline can be smoke-tested without real data.

Produces:
  - LULC classification rasters (2000-2024, 5-class)
  - LandTrendr disturbance rasters (YOD, MAG, DUR, MPY)
  - Study boundary shapefile
  - Training sample GeoJSON (5 classes)

All outputs conform to the conventions expected by analysis_lib/ steps 1-10.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np

_T0 = time.time()

def _log(msg=""):
    print(f"  [{time.time()-_T0:6.0f}s] {msg}", flush=True)


def generate_synthetic(output_dir: str) -> dict:
    """
    Generate synthetic Dabaoshan-style dataset for pipeline smoke test.

    Parameters
    ----------
    output_dir : str    Output directory for all synthetic files.

    Returns
    -------
    dict with keys: files, config_path
    """
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "outputs").mkdir(exist_ok=True)
    (out / "landtrendr").mkdir(exist_ok=True)
    (out / "samples").mkdir(exist_ok=True)

    files_generated = []
    rng = np.random.RandomState(42)

    # Study area: ~15 km², centered on Dabaoshan (113.72°E, 24.56°N)
    # 30m pixels: ~130 cols × 130 rows
    n_cols, n_rows = 130, 130
    pixel_area_ha = 0.09  # 30m × 30m

    _log("生成合成 LULC 分类栅格 (2000-2024)...")

    for year in range(2000, 2025):
        # Create a landscape that transitions from degraded → restored
        # Early years: more unrestored (class 3)
        # Mid years: transition → more recovering (class 4)
        # Late years: more stable_vegetation (class 5)

        lulc = np.zeros((n_rows, n_cols), dtype=np.uint8)

        # Base pattern: core mining area in center
        cx, cy = n_cols // 2, n_rows // 2
        for r in range(n_rows):
            for c in range(n_cols):
                dist_center = np.sqrt(((r - cy) / n_rows) ** 2 + ((c - cx) / n_cols) ** 2)

                if year <= 2012:
                    # Degradation period
                    if dist_center < 0.12:
                        lulc[r, c] = 3  # unrestored (bare mine)
                    elif dist_center < 0.18:
                        lulc[r, c] = 2  # built_up
                    elif dist_center < 0.35:
                        lulc[r, c] = rng.choice([3, 4], p=[0.7, 0.3])
                    else:
                        lulc[r, c] = rng.choice([4, 5], p=[0.3, 0.7])
                elif year <= 2018:
                    # Transition period
                    if dist_center < 0.08:
                        lulc[r, c] = 3
                    elif dist_center < 0.15:
                        lulc[r, c] = rng.choice([3, 4], p=[0.4, 0.6])
                    elif dist_center < 0.30:
                        lulc[r, c] = rng.choice([4, 5], p=[0.5, 0.5])
                    else:
                        lulc[r, c] = 5
                else:
                    # Consolidation period
                    if dist_center < 0.05:
                        lulc[r, c] = rng.choice([3, 4], p=[0.2, 0.8])
                    elif dist_center < 0.20:
                        lulc[r, c] = rng.choice([4, 5], p=[0.3, 0.7])
                    else:
                        lulc[r, c] = 5

                # Water bodies in corners (class 1)
                if (r < 3 or r > n_rows - 4) and (c < 3 or c > n_cols - 4):
                    if rng.random() < 0.5:
                        lulc[r, c] = 1

        # Write as GeoTIFF if rasterio available
        tif_path = out / "outputs" / f"lulc_{year}.tif"
        try:
            import rasterio
            from rasterio.transform import from_origin
            # Dabaoshan bounding box (approx EPSG:32649)
            xmin, ymax = 713000, 2718000
            transform = from_origin(xmin, ymax, 30, 30)
            with rasterio.open(
                tif_path, 'w',
                driver='GTiff', height=n_rows, width=n_cols,
                count=1, dtype='uint8', crs='EPSG:32649', transform=transform,
            ) as dst:
                dst.write(lulc, 1)
            files_generated.append(str(tif_path.relative_to(out)))
        except ImportError:
            # Fallback: save as .npy
            np.save(str(tif_path.with_suffix('.npy')), lulc)
            files_generated.append(str(tif_path.with_suffix('.npy').relative_to(out)))

    _log("生成合成 LandTrendr 扰动栅格...")

    # YOD: Year of Detection (2013-2024 window)
    yod = np.full((n_rows, n_cols), 0, dtype=np.int16)
    mag = np.zeros((n_rows, n_cols), dtype=np.float32)
    dur = np.zeros((n_rows, n_cols), dtype=np.int16)
    mpy = np.zeros((n_rows, n_cols), dtype=np.float32)

    disturbed_px = 0
    for r in range(n_rows):
        for c in range(n_cols):
            dist_center = np.sqrt(((r - cy) / n_rows) ** 2 + ((c - cx) / n_cols) ** 2)
            # Disturbance more likely near mine center
            p_disturb = max(0, 0.5 - dist_center * 1.5)
            if rng.random() < p_disturb:
                yr = rng.randint(2013, 2021)  # earlier disturbances near center
                yod[r, c] = yr
                mag[r, c] = rng.uniform(0.2, 0.8) * (1.0 - dist_center)
                dur[r, c] = rng.choice([1, 2, 3], p=[0.5, 0.3, 0.2])
                mpy[r, c] = mag[r, c] / max(dur[r, c], 1)
                disturbed_px += 1

    _log(f"  扰动像元数: {disturbed_px} ({disturbed_px * pixel_area_ha:.1f} ha)")

    for name, arr in [("yod_2009_2024", yod), ("mag_2009_2024", mag),
                       ("dur_2009_2024", dur), ("magperyear_2009_2024", mpy)]:
        tif_path = out / "landtrendr" / f"{name}.tif"
        try:
            import rasterio
            from rasterio.transform import from_origin
            xmin, ymax = 713000, 2718000
            transform = from_origin(xmin, ymax, 30, 30)
            dtype = 'int16' if name.startswith(('yod', 'dur')) else 'float32'
            with rasterio.open(
                tif_path, 'w',
                driver='GTiff', height=n_rows, width=n_cols,
                count=1, dtype=dtype, crs='EPSG:32649', transform=transform,
            ) as dst:
                dst.write(arr, 1)
        except ImportError:
            np.save(str(tif_path.with_suffix('.npy')), arr)
        files_generated.append(str(tif_path.relative_to(out)))

    _log("生成 AOI 边界 (GeoJSON)...")
    aoi_geojson = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {"name": "Dabaoshan_Synthetic_AOI"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [113.68, 24.515], [113.76, 24.515],
                    [113.76, 24.585], [113.68, 24.585],
                    [113.68, 24.515]
                ]]
            }
        }]
    }
    aoi_path = out / "samples" / "aoi.geojson"
    aoi_path.write_text(json.dumps(aoi_geojson, indent=2), encoding="utf-8")
    files_generated.append(str(aoi_path.relative_to(out)))

    _log("生成训练样本 (GeoJSON)...")
    classes = {
        "water": (1, 0.02),
        "built_up": (2, 0.10),
        "unrestored": (3, 0.15),
        "recovering": (4, 0.25),
        "stable_vegetation": (5, 0.48),
    }
    for cls_name, (cls_val, frac) in classes.items():
        n_pts = int(200 * frac)
        features = []
        for _ in range(n_pts):
            lon = rng.uniform(113.685, 113.755)
            lat = rng.uniform(24.520, 24.580)
            features.append({
                "type": "Feature",
                "properties": {"lc": cls_val, "class": cls_name},
                "geometry": {"type": "Point", "coordinates": [lon, lat]}
            })
        geojson = {"type": "FeatureCollection", "features": features}
        sample_path = out / "samples" / f"{cls_name}.geojson"
        sample_path.write_text(json.dumps(geojson, indent=2), encoding="utf-8")
        files_generated.append(str(sample_path.relative_to(out)))

    _log("写入配置文件...")
    config = {
        "_description": "Synthetic Dabaoshan dataset — auto-generated for pipeline smoke test",
        "output_dir": str(out / "analysis_output"),
        "crs": "EPSG:32649",
        "steps": ["dist", "class", "land", "carbon", "hq", "sdr", "merge", "corr", "regress", "path"],
        "study_area": {
            "boundary_shp": str(aoi_path),
            "pixel_area_ha": 0.09,
            "raster_res_m": 30,
        },
        "landtrendr": {
            "raster_dir": str(out / "landtrendr"),
            "yod_raster": "yod_2009_2024.tif",
            "mag_raster": "mag_2009_2024.tif",
            "dur_raster": "dur_2009_2024.tif",
            "mpy_raster": "magperyear_2009_2024.tif",
            "yod_range": [2013, 2024],
            "generate_figures": True,
        },
        "lulc": {
            "raster_dir": str(out / "outputs"),
            "raster_pattern": "lulc_{year}.tif",
            "year_range": [2000, 2024],
            "classes": {"water": 1, "built_up": 2, "unrestored": 3, "recovering": 4, "stable_vegetation": 5},
        },
    }
    config_path = out / "config_synthetic.json"
    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    files_generated.append(str(config_path.relative_to(out)))

    _log(f"完成 — 共生成了 {len(files_generated)} 个文件")
    _log(f"输出目录: {out}")

    return {
        "files": files_generated,
        "config_path": str(config_path),
        "n_lulc_years": 25,
        "n_disturbed_pixels": disturbed_px,
        "disturbed_area_ha": round(disturbed_px * pixel_area_ha, 1),
    }
