"""
eco_toolbox GEE Bridge ── wraps gee_lib/ functions
=====================================================================
Provides a clean API for the web backend to call GEE classification
without worrying about ee.Initialize, asset paths, etc.

All imports are from the local gee_lib/ directory.

Usage from backend:
    from services.gee_bridge import run_landsat_classification
    result = run_landsat_classification(...)
"""
from __future__ import annotations

import sys
from pathlib import Path

# ── Path setup ──
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # eco_toolbox/
sys.path.insert(0, str(BASE_DIR))                          # for "from gee_lib import ..."
sys.path.insert(0, str(BASE_DIR / "gee_lib"))


def initialize_gee(project_id: str) -> bool:
    """Initialize GEE with the given GCP project. Returns True if successful."""
    try:
        import ee
        ee.Initialize(project=project_id)
        n = ee.Number(42).add(8).getInfo()
        assert n == 50
        return True
    except Exception as e:
        print(f"GEE init failed: {e}")
        return False


def load_training_samples(
    water_asset: str,
    built_up_asset: str,
    unrestored_asset: str,
    recovering_asset: str,
    stable_veg_asset: str,
    aoi_asset: str = "projects/ee-skyscanding/assets/Final_Reprojected_zxy",
) -> dict:
    """Load training samples and AOI from GEE assets."""
    try:
        import ee
        from gee_lib.load_samples import (
            load_aoi,
            load_samples_from_assets,
            summarize,
        )
        aoi = load_aoi(aoi_asset)
        samples = load_samples_from_assets(
            water_asset, built_up_asset, unrestored_asset,
            recovering_asset, stable_veg_asset,
        )
        summary = summarize(samples)
        return {"aoi": aoi, "samples": samples, "summary": summary}
    except Exception as e:
        return {"error": str(e)}


def run_landsat_svm_year(
    year: int,
    samples,  # ee.FeatureCollection
    aoi,      # ee.FeatureCollection
    cloud_threshold: int = 20,
    gamma: float = 1.0,
    cost: float = 100.0,
) -> dict | None:
    """
    Run a single year's Landsat SVM classification.
    Returns {"year":..., "best_sensor":..., "oa":..., "kappa":..., "all_candidates":[...]} or None.
    """
    try:
        import ee

        from gee_lib.composites import (
            landsat_sr_annual_composite,
            landsat_toa_annual_composite,
        )
        from gee_lib.indices import add_all_indices, add_texture_features, BANDS_WITH_TEXTURE
        from gee_lib.svm_classify import train_and_classify_svm

        # Build composites
        sr_dict = landsat_sr_annual_composite(year, cloud_threshold, aoi)
        toa_dict = landsat_toa_annual_composite(year, cloud_threshold, aoi)

        candidates = [
            ("Landsat7_SR", sr_dict.get("Landsat7_SR")),
            ("Landsat7_TOA", toa_dict.get("Landsat7_TOA")),
        ]
        if year >= 2013:
            candidates.append(("Landsat89_SR", sr_dict.get("Landsat89_SR")))
            candidates.append(("Landsat89_TOA", toa_dict.get("Landsat89_TOA")))

        results = []
        for sensor_id, base_image in candidates:
            if base_image is None:
                continue
            img = add_texture_features(
                add_all_indices(
                    base_image.select(["Blue", "Green", "Red", "NIR", "SWIR1", "SWIR2"])
                )
            ).set("isDummy", base_image.get("isDummy"))

            result = train_and_classify_svm(
                img, sensor_id, BANDS_WITH_TEXTURE, samples, aoi,
                use_balancing=True, gamma=gamma, cost=cost,
            )
            if result is not None:
                results.append(result)

        if not results:
            return None

        results.sort(key=lambda r: r.score, reverse=True)
        best = results[0]
        return {
            "year": year,
            "best_sensor": best.name,
            "oa": float(best.oa),
            "kappa": float(best.kappa),
            "all_candidates": [
                {"name": r.name, "oa": float(r.oa), "kappa": float(r.kappa)}
                for r in results
            ],
        }
    except Exception as e:
        return {"year": year, "error": str(e)}


def download_classification(
    image,       # ee.Image
    year: int,
    aoi,         # ee.FeatureCollection
    output_dir: str | None = None,
) -> str:
    """Download classification result as GeoTIFF. Returns local file path."""
    import ee
    import urllib.request
    import io as _io
    import zipfile

    out_dir = Path(output_dir) if output_dir else BASE_DIR / "workspace" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    url = image.toByte().getDownloadURL({
        "scale": 30,
        "crs": "EPSG:32649",
        "region": aoi.geometry(),
        "format": "GEO_TIFF",
    })

    out_path = out_dir / f"lulc_{year}.tif"
    with urllib.request.urlopen(url) as resp:
        data = resp.read()

    if data[:2] == b"PK":
        with zipfile.ZipFile(_io.BytesIO(data)) as zf:
            tif_name = next(n for n in zf.namelist() if n.lower().endswith(".tif"))
            with zf.open(tif_name) as src, open(out_path, "wb") as dst:
                dst.write(src.read())
    else:
        out_path.write_bytes(data)

    return str(out_path.resolve())
