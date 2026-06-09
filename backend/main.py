"""
eco_toolbox v2 — FastAPI Backend
=================================
Dual-entry GIS Ecological Research Toolbox:
  Entry A: Local raster import (offline analysis pipeline)
  Entry B: GEE SVM classification → download → analysis pipeline

Extended tools: GWR scenario prediction, corridor analysis, synthetic data demo.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import sys
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

if getattr(sys, 'frozen', False):
    # PyInstaller: all files extracted under sys._MEIPASS
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(BASE_DIR / "backend"))
sys.path.insert(0, str(BASE_DIR / "analysis_lib"))

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(
    title="eco_toolbox v2",
    description="GIS Ecological Research Toolbox — Dual-entry spatial analysis pipeline",
    version="2.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

workspace_dir = BASE_DIR / "workspace"
workspace_dir.mkdir(exist_ok=True)
(workspace_dir / "outputs").mkdir(exist_ok=True)
(workspace_dir / "landtrendr").mkdir(exist_ok=True)
(workspace_dir / "samples").mkdir(exist_ok=True)

tasks: dict[str, dict] = {}

# =============================================================================
# Static files
# =============================================================================
@app.get("/")
async def serve_frontend():
    return FileResponse(BASE_DIR / "frontend" / "index.html")

@app.get("/frontend/{fp:path}")
async def serve_static(fp: str):
    p = BASE_DIR / "frontend" / fp
    if p.exists(): return FileResponse(p)
    raise HTTPException(404)

# =============================================================================
# Server status
# =============================================================================
@app.get("/api/status")
async def status():
    return {
        "status": "online", "version": "2.0.0",
        "workspace": str(workspace_dir),
        "modules": {
            "analysis_lib": str(BASE_DIR / "analysis_lib"),
            "gee_lib": str(BASE_DIR / "gee_lib"),
        }
    }

@app.get("/api/workspace")
async def list_workspace():
    files = []
    for f in workspace_dir.rglob("*"):
        if f.is_file():
            files.append({"name": str(f.relative_to(workspace_dir)), "type": "file", "size": f.stat().st_size})
        elif f.is_dir() and not any(p.name.startswith('__') for p in f.parents if p != workspace_dir):
            pass  # skip internal dirs
    return {"workspace": str(workspace_dir), "files": files}

# =============================================================================
# Entry A: Local Raster Import
# =============================================================================
@app.post("/api/raster/upload")
async def upload_rasters(
    rasters: list[UploadFile] = File(...),
    year_start: str = Form("2000"),
    year_end: str = Form("2024"),
    crs: str = Form("EPSG:32649"),
):
    """Import pre-classified LULC GeoTIFFs from any source (ENVI/ArcGIS/QGIS/GEE)."""
    out_dir = workspace_dir / "outputs"
    out_dir.mkdir(exist_ok=True)
    saved = []
    for f in rasters:
        # Use original filename if it matches lulc_YYYY pattern, otherwise infer year
        name = f.filename
        data = await f.read()
        dest = out_dir / name
        dest.write_bytes(data)
        saved.append(name)

    return {
        "message": f"已导入 {len(saved)} 个栅格文件",
        "files": saved,
        "output_dir": str(out_dir),
        "year_range": [int(year_start), int(year_end)],
        "crs": crs,
        "next": "可直接运行 10步生态分析管道（离线）"
    }

@app.get("/api/raster/list")
async def list_rasters():
    out_dir = workspace_dir / "outputs"
    if not out_dir.exists():
        return {"rasters": []}
    rasters = []
    for f in sorted(out_dir.glob("*.tif")):
        rasters.append({"name": f.name, "size_mb": round(f.stat().st_size / 1024 / 1024, 2)})
    return {"rasters": rasters, "dir": str(out_dir)}

# =============================================================================
# AOI Import — upload shapefile/GeoJSON and return GeoJSON for map display
# =============================================================================
@app.post("/api/aoi/upload")
async def upload_aoi(files: list[UploadFile] = File(...)):
    """
    Accept:
      - Single .geojson / .json
      - Single .zip (containing .shp+.dbf+.shx+.prj)
      - Multiple shapefile components (.shp, .dbf, .shx, .prj together)

    Returns parsed GeoJSON for Leaflet display.
    """
    aoi_dir = workspace_dir / "aoi"
    aoi_dir.mkdir(exist_ok=True)

    geojson, error = await _parse_gis_upload(files, aoi_dir)
    if geojson:
        cache_path = aoi_dir / "aoi.geojson"
        cache_path.write_text(json.dumps(geojson), encoding="utf-8")
        return {
            "status": "ok",
            "filename": files[0].filename,
            "geojson": geojson,
            "cached": str(cache_path),
            "center": _compute_geojson_center(geojson),
        }
    return {"status": "error", "message": error}


def _compute_geojson_center(gj: dict) -> list | None:
    """Compute centroid of the first feature for map centering."""
    try:
        features = gj.get("features", [])
        if not features:
            return None
        geom = features[0].get("geometry", {})
        coords = geom.get("coordinates", [])
        if geom.get("type") == "Polygon":
            ring = coords[0]
            lons = [p[0] for p in ring]
            lats = [p[1] for p in ring]
            return [sum(lats) / len(lats), sum(lons) / len(lons)]
        elif geom.get("type") == "MultiPolygon":
            ring = coords[0][0]
            lons = [p[0] for p in ring]
            lats = [p[1] for p in ring]
            return [sum(lats) / len(lats), sum(lons) / len(lons)]
        elif geom.get("type") == "Point":
            return [coords[1], coords[0]]
    except Exception:
        pass
    return None

# =============================================================================
# Shared GIS file parser (handles .geojson, .zip, or .shp+.dbf+.shx+.prj)
# =============================================================================
async def _parse_gis_upload(files: list[UploadFile], dest_dir: Path) -> tuple[dict | None, str | None]:
    """
    Parse uploaded GIS files into a GeoDataFrame, returning (geojson_dict, error).
    Supports: single .geojson/.json, single .zip, or shapefile components together.
    """
    import io, tempfile, zipfile

    if not files:
        return None, "No files uploaded."

    file_data = []
    for f in files:
        data = await f.read()
        name = f.filename or "unknown"
        file_data.append((name, data))
        (dest_dir / name).write_bytes(data)

    names = [n.lower() for n, _ in file_data]

    # Case 1: Single GeoJSON
    if len(files) == 1 and (names[0].endswith(".geojson") or names[0].endswith(".json")):
        try:
            geojson = json.loads(file_data[0][1].decode("utf-8"))
            return geojson, None
        except Exception as e:
            return None, f"Invalid GeoJSON: {e}"

    # Case 2: Single ZIP
    if len(files) == 1 and names[0].endswith(".zip"):
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                with zipfile.ZipFile(io.BytesIO(file_data[0][1])) as zf:
                    zf.extractall(tmpdir)
                shp_files = list(Path(tmpdir).glob("*.shp"))
                if not shp_files:
                    return None, "No .shp found in zip."
                import geopandas as gpd
                gdf = gpd.read_file(str(shp_files[0]))
                if gdf.crs and gdf.crs.to_epsg() != 4326:
                    gdf = gdf.to_crs("EPSG:4326")
                return json.loads(gdf.to_json()), None
        except ImportError:
            return None, "geopandas not available."
        except Exception as e:
            return None, f"Failed to parse zip: {e}"

    # Case 3: Shapefile components (.shp + .dbf + .shx ...)
    shp_names = [n for n in names if n.endswith(".shp")]
    if shp_names:
        try:
            import geopandas as gpd
            shp_path = dest_dir / shp_names[0]
            gdf = gpd.read_file(str(shp_path))
            if gdf.crs and gdf.crs.to_epsg() != 4326:
                gdf = gdf.to_crs("EPSG:4326")
            return json.loads(gdf.to_json()), None
        except ImportError:
            return None, "geopandas not available."
        except Exception as e:
            return None, f"Failed to parse shapefile: {e}"

    return None, "Unsupported format. Upload .geojson, .zip, or .shp+.dbf+.shx+.prj."


def _compute_geojson_center(gj: dict) -> list | None:
    """Compute centroid of the first feature for map centering."""
    try:
        features = gj.get("features", [])
        if not features: return None
        geom = features[0].get("geometry", {})
        coords = geom.get("coordinates", [])
        if geom.get("type") == "Polygon":
            ring = coords[0]
            lons, lats = [p[0] for p in ring], [p[1] for p in ring]
            return [sum(lats)/len(lats), sum(lons)/len(lons)]
        elif geom.get("type") == "MultiPolygon":
            ring = coords[0][0]
            lons, lats = [p[0] for p in ring], [p[1] for p in ring]
            return [sum(lats)/len(lats), sum(lons)/len(lons)]
        elif geom.get("type") == "Point":
            return [coords[1], coords[0]]
    except Exception: pass
    return None

# =============================================================================
# Training Samples Import
# =============================================================================
CLASS_COLORS = {
    1: "#2196f3", 2: "#f44336", 3: "#795548", 4: "#4caf50", 5: "#2e7d32",
    "water": "#2196f3", "built_up": "#f44336", "unrestored": "#795548",
    "recovering": "#4caf50", "stable_vegetation": "#2e7d32",
}
CLASS_NAMES = {1: "Water", 2: "Built-up", 3: "Unrestored", 4: "Recovering", 5: "Stable Vegetation"}

@app.post("/api/samples/upload-shp")
async def upload_samples_shapefile(files: list[UploadFile] = File(...), class_field: str = Form("lc")):
    """
    Training samples upload. Accepts:
      - Single .geojson / .json with class attribute
      - Single .zip containing shapefile
      - Multiple shapefile components (.shp, .dbf, .shx, .prj) together

    Class field auto-detected: lc, class, CLASS, type, category, label.
    """
    samples_dir = workspace_dir / "samples"
    samples_dir.mkdir(exist_ok=True)

    geojson, error = await _parse_gis_upload(files, samples_dir)
    if error:
        return {"status": "error", "message": error}
    if not geojson:
        return {"status": "error", "message": "No geometry found."}

    try:
        import geopandas as gpd
        gdf = gpd.GeoDataFrame.from_features(geojson["features"], crs="EPSG:4326")

        cls_col = class_field
        if cls_col not in gdf.columns:
            for candidate in ["lc", "class", "CLASS", "type", "category", "label"]:
                if candidate in gdf.columns:
                    cls_col = candidate
                    break
            else:
                gdf["_class"] = 1
                cls_col = "_class"

        features_by_class = {}
        for cls_val in gdf[cls_col].unique():
            subset = gdf[gdf[cls_col] == cls_val]
            color = CLASS_COLORS.get(cls_val, "#ffffff")
            label = CLASS_NAMES.get(cls_val, str(cls_val))
            features_by_class[str(cls_val)] = {
                "label": label, "color": color,
                "count": len(subset),
                "geojson": json.loads(subset.to_json()),
            }

        cache_path = samples_dir / "training_samples.geojson"
        cache_path.write_text(json.dumps(geojson), encoding="utf-8")

        return {
            "status": "ok", "filename": files[0].filename,
            "class_field": cls_col, "total_features": len(gdf),
            "classes": features_by_class, "cached": str(cache_path),
            "class_names": {str(k): v["label"] for k, v in features_by_class.items()},
            "class_colors": {str(k): v["color"] for k, v in features_by_class.items()},
        }
    except ImportError:
        return {"status": "error", "message": "geopandas not available."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# =============================================================================
# Entry B: GEE SVM Classification (Simplified — kernel/gamma/cost only)
# =============================================================================
@app.post("/api/classify/start")
async def start_classification(payload: dict):
    """
    Start GEE SVM classification with simplified params.
    Payload: {mode, start_year, end_year, kernel, gamma, cost, project_id}
    """
    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {
        "id": task_id, "type": "classification", "status": "pending",
        "progress": 0, "payload": payload, "logs": [], "result": None,
        "created": datetime.now().isoformat(),
    }
    log_msg = (
        f"GEE SVM: mode={payload.get('mode','landsat')}, "
        f"years={payload.get('start_year')}-{payload.get('end_year')}, "
        f"kernel={payload.get('kernel','RBF')}, gamma={payload.get('gamma',1.0)}, cost={payload.get('cost',100)}"
    )
    tasks[task_id]["logs"].append(log_msg)
    return {"task_id": task_id, "status": "pending", "message": log_msg}

@app.get("/api/classify/status/{task_id}")
async def classify_status(task_id: str):
    task = tasks.get(task_id)
    if not task: raise HTTPException(404, f"Task {task_id} not found")
    return task

@app.get("/api/classify/gee-requirements")
async def gee_requirements():
    return {
        "needs_gee_account": True,
        "needs_gcp_project": True,
        "auth_url": "https://code.earthengine.google.com",
        "simplified_params": ["kernel (RBF/LINEAR/POLY)", "gamma", "cost"],
        "auto_handled": ["云掩膜", "年度合成", "光谱指数(NDVI/EVI/NDWI/NDBI/MNDWI/FVC)", "GLCM纹理", "Z-score归一化", "类别均衡", "训练/测试分割", "OA/Kappa精度评估"],
    }

# =============================================================================
# LandTrendr — Complete runnable GEE JS script (official LT-GEE module)
# Adapted from: Regional-ecological-time-series-monitoring-based-on-LandTrendr
#   (MIT (c) 2024 zplzmzmpl) and eMapR LT-GEE (Braaten/Yang/Kennedy, OSU)
# =============================================================================
@app.post("/api/landtrendr/gen-script")
async def gen_landtrendr_script(payload: dict):
    start = payload.get("start_year", 2009)
    end = payload.get("end_year", 2024)
    index = payload.get("index", "NBR")
    aoi_coords = payload.get("aoi_coords", None)

    aoi_block = _aoi_js(aoi_coords)
    days = "06-20" if index.upper() in ("NDVI", "NBR") else "01-01"
    day_end = "09-20" if index.upper() in ("NDVI", "NBR") else "12-31"

    script = f"""// ====================================================================
// eco_toolbox v2 — LandTrendr Disturbance Detection (Complete)
// ====================================================================
// Generated: {start}-{end}, index={index}
// Module: users/emaprlab/public:Modules/LandTrendr.js (LT-GEE)
// Produces 6 bands: YOD, MAG, DUR, PREVAL, RATE, DSNR
// Adapted from Regional-ecological-time-series-monitoring-based-on-LandTrendr
//   MIT (c) 2024 zplzmzmpl — eMapR LT-GEE (Braaten/Yang/Kennedy, OSU)
// ====================================================================

// 1. Load module
var ltgee = require('users/emaprlab/public:Modules/LandTrendr.js');

// 2. Study area
{aoi_block}

// 3. Parameters
var startYear = {start};
var endYear   = {end};
var startDay  = '{days}';
var endDay    = '{day_end}';
var index     = '{index}';
var maskThese = ['cloud', 'shadow', 'snow', 'water'];

var runParams = {{
  maxSegments: 6, spikeThreshold: 0.9, vertexCountOvershoot: 3,
  preventOneYearRecovery: true, recoveryThreshold: 0.25,
  pvalThreshold: 0.05, bestModelProportion: 0.75, minObservationsNeeded: 6
}};

var changeParams = {{
  delta: 'gain', sort: 'greatest',
  year:   {{checked:true, start:startYear, end:endYear}},
  mag:    {{checked:true, value:200, operator:'>'}},
  dur:    {{checked:true, value:1,   operator:'>'}},
  preval: {{checked:false, value:300, operator:'>'}},
  mmu:    {{checked:false, value:11}}, index: index
}};

// 4. Run + get change map
print('Running LandTrendr ' + startYear + '-' + endYear + '...');
var lt = ltgee.runLT(startYear, endYear, startDay, endDay, aoi, index, [], runParams, maskThese);
var changeImg = ltgee.getChangeMap(lt, changeParams);
print('Change map bands:', changeImg.bandNames());

// 5. Visualize
var pal = ['#9400D3','#4B0082','#0000FF','#00FF00','#FFFF00','#FF7F00','#FF0000'];
Map.centerObject(aoi, 11);
Map.addLayer(changeImg.select(['mag']), {{min:200, max:800, palette:pal}}, 'Magnitude');
Map.addLayer(changeImg.select(['yod']), {{min:startYear, max:endYear, palette:pal}}, 'Year of Detection');

// 6. Export 6 bands to Drive
var region = aoi.buffer(10000).bounds();
var crs = 'EPSG:4326';
var folder = 'eco_LT_{start}_{end}_{index}';
[{{n:'yod',d:'Year of Detection'}},{{n:'mag',d:'Magnitude'}},{{n:'dur',d:'Duration'}},
 {{n:'preval',d:'Pre-disturbance Value'}},{{n:'rate',d:'Rate (mag/dur)'}},{{n:'dsnr',d:'DSNR*100'}}]
.forEach(function(b){{
  Export.image.toDrive({{image:changeImg.select(b.n).clip(region).unmask(0).double(),
    description:folder+'_'+b.n, folder:folder, fileNamePrefix:folder+'_'+b.n,
    region:region, scale:30, crs:crs, maxPixels:1e13}});
  print('Queued: '+b.n+' ('+b.d+')');
}});
print('=== DONE — 6 bands queued to Drive/'+folder+' ===');

// 7. OPTIONAL: Fitted Time Series (uncomment to export annual NBR_fit stack)
// var ltInfo = lt.getInfo();
// ltInfo.bands.forEach(function(b){{if(b.id.indexOf('ftv_')>=0){{
//   var bnames=[]; for(var y=startYear;y<=endYear;y++) bnames.push('NBR_fit_'+y);
//   Export.image.toDrive({{image:lt.select([b.id]).arrayFlatten([bnames]).round().toShort()
//     .clip(region).unmask(0),description:folder+'_NBR_fitted',folder:folder,
//     fileNamePrefix:folder+'_NBR_fitted',region:region,scale:30,crs:crs,maxPixels:1e13}});
// }}}});
"""
    return {
        "script": script,
        "instructions": "Paste into https://code.earthengine.google.com → Run → Export 6 bands to Drive.\n"
                        "Optional: uncomment §7 for full fitted NBR time series."
    }


def _aoi_js(coords) -> str:
    if coords and len(coords) >= 4:
        pts = ",\n    ".join(f"[{p[0]:.6f}, {p[1]:.6f}]" for p in coords)
        return f"var aoi = ee.Geometry.Polygon([[\n    {pts}\n  ]]);"
    return ("// REPLACE with your study area:\n"
            "var aoi = ee.Geometry.Polygon([[\n"
            "  [113.68,24.515],[113.76,24.515],[113.76,24.585],[113.68,24.585],[113.68,24.515]\n"
            "]]);  // Dabaoshan example")

# =============================================================================
# Analysis Pipeline (10-step)
# =============================================================================
@app.post("/api/analysis/start")
async def start_analysis(payload: dict):
    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {
        "id": task_id, "type": "analysis", "status": "pending",
        "progress": 0, "current_step": None, "payload": payload,
        "logs": [], "created": datetime.now().isoformat(), "step_results": {},
    }
    return {"task_id": task_id, "status": "pending", "steps": payload.get("steps", [])}

@app.get("/api/analysis/steps")
async def list_steps():
    from services.analysis_bridge import STEP_INFO
    return {"steps": [{"id": k, **v} for k, v in STEP_INFO.items()]}

@app.post("/api/analysis/step/{step_id}")
async def run_step(step_id: str, payload: dict = {}):
    """Run a single analysis step."""
    try:
        from services.analysis_bridge import run_step as _run
        config = payload if payload else _default_config()
        result = _run(step_id, config)
        return result
    except Exception as e:
        return {"status": "error", "step": step_id, "message": str(e)}

@app.get("/api/analysis/results/{task_id}")
async def analysis_results(task_id: str):
    task = tasks.get(task_id)
    if not task: raise HTTPException(404, f"Task {task_id} not found")
    return task.get("step_results", {})

# =============================================================================
# Config generation
# =============================================================================
@app.post("/api/config/generate")
async def generate_config(payload: dict):
    from services.analysis_bridge import generate_config_from_ui
    config = generate_config_from_ui(payload)
    cfg_path = workspace_dir / "analysis_config.json"
    cfg_path.write_text(json.dumps(config, indent=2, ensure_ascii=False))
    return {"config": config, "path": str(cfg_path)}

def _default_config() -> dict:
    return {
        "output_dir": str(workspace_dir / "analysis_output"),
        "crs": "EPSG:32649",
        "steps": ["dist","class","land","carbon","hq","sdr","merge","corr","regress","path"],
        "study_area": {
            "boundary_shp": str(workspace_dir / "samples" / "aoi.shp"),
            "pixel_area_ha": 0.09, "raster_res_m": 30,
        },
        "landtrendr": {
            "raster_dir": str(workspace_dir / "landtrendr"),
            "yod_raster": "yod_2009_2024.tif",
            "mag_raster": "mag_2009_2024.tif",
            "dur_raster": "dur_2009_2024.tif",
            "mpy_raster": "magperyear_2009_2024.tif",
            "yod_range": [2013, 2024], "generate_figures": True,
        },
        "lulc": {
            "raster_dir": str(workspace_dir / "outputs"),
            "raster_pattern": "lulc_{year}.tif",
            "year_range": [2000, 2024],
            "classes": {"water":1,"built_up":2,"unrestored":3,"recovering":4,"stable_vegetation":5},
        },
    }

# =============================================================================
# Extended Tools — GWR Scenario Prediction
# =============================================================================
@app.post("/api/pipeline/gwr")
async def run_gwr_pipeline(payload: dict):
    """
    Run GWR scenario prediction.
    Payload: {model, cell_size, zones, config_path?}
    """
    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {"id": task_id, "type": "gwr", "status": "running", "payload": payload}

    try:
        sys.path.insert(0, str(BASE_DIR / "analysis_lib"))
        from gwr_pipeline import run_gwr_prediction
        result = run_gwr_prediction(
            output_dir=str(workspace_dir / "gwr_output"),
            model=payload.get("model", "mgwr"),
            cell_size=payload.get("cell_size", 100),
            zones=payload.get("zones", {"core": 1.5, "buffer": 1.2}),
            config_path=payload.get("config_path"),
        )
        tasks[task_id]["status"] = "done"
        tasks[task_id]["result"] = result
        return {"status": "ok", "task_id": task_id, "summary": result.get("summary", ""), "output": result}
    except ImportError as e:
        return {"status": "warning", "message": f"GWR 模块不可用: {e}。请安装 mgwr 和 libpysal。"}
    except Exception as e:
        tasks[task_id]["status"] = "error"
        return {"status": "error", "message": str(e)}

# =============================================================================
# Extended Tools — Ecological Corridor Analysis
# =============================================================================
@app.post("/api/pipeline/corridor")
async def run_corridor_analysis(payload: dict):
    """Run ecological corridor analysis using networkx."""
    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {"id": task_id, "type": "corridor", "status": "running"}

    try:
        sys.path.insert(0, str(BASE_DIR / "analysis_lib"))
        from corridor_analysis import run_corridor
        result = run_corridor(
            output_dir=str(workspace_dir / "corridor_output"),
            resistance_source=payload.get("resistance", "lulc"),
            min_patch_area_ha=payload.get("min_area", 5),
            max_corridor_distance_m=payload.get("max_dist", 5000),
        )
        tasks[task_id]["status"] = "done"
        tasks[task_id]["result"] = result
        return {"status": "ok", "task_id": task_id, "summary": result.get("summary", ""), "output": result}
    except ImportError as e:
        return {"status": "warning", "message": f"廊道分析模块不可用: {e}。请安装 networkx。"}
    except Exception as e:
        tasks[task_id]["status"] = "error"
        return {"status": "error", "message": str(e)}

# =============================================================================
# Extended Tools — Synthetic Data Demo
# =============================================================================
@app.post("/api/pipeline/synthetic")
async def generate_synthetic_data():
    """Generate synthetic Dabaoshan-like dataset for pipeline smoke test."""
    task_id = str(uuid.uuid4())[:8]
    tasks[task_id] = {"id": task_id, "type": "synthetic", "status": "running"}

    try:
        sys.path.insert(0, str(BASE_DIR / "analysis_lib"))
        from synthetic_data import generate_synthetic
        out_dir = workspace_dir / "synthetic_demo"
        result = generate_synthetic(output_dir=str(out_dir))
        tasks[task_id]["status"] = "done"
        tasks[task_id]["result"] = result
        return {"status": "ok", "task_id": task_id, "path": str(out_dir), "files": result.get("files", [])}
    except ImportError as e:
        return {"status": "warning", "message": f"合成数据模块不可用: {e}"}
    except Exception as e:
        tasks[task_id]["status"] = "error"
        return {"status": "error", "message": str(e)}

# =============================================================================
# Extended Tools — Fitted Time Series Analysis
# =============================================================================
@app.post("/api/pipeline/fitted")
async def run_fitted_analysis(payload: dict):
    """Analyse LandTrendr fitted time series band stacks."""
    try:
        sys.path.insert(0, str(BASE_DIR / "analysis_lib"))
        from fitted_ts import split_fitted_bands
        result = split_fitted_bands(
            fitted_raster_path=payload.get("raster_path", str(workspace_dir / "landtrendr" / "NBR_fitted.tif")),
            output_dir=str(workspace_dir / "fitted_output"),
            index_name=payload.get("index", "NBR"),
            year_start=payload.get("year_start", 2000),
            year_end=payload.get("year_end", 2024),
        )
        return {"status": "ok", "result": result}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# =============================================================================
# Extended Tools — K-Shape Temporal Clustering (Step 11)
# =============================================================================
@app.post("/api/pipeline/kshape")
async def run_kshape(payload: dict):
    """Run K-Shape clustering on fitted time series."""
    try:
        sys.path.insert(0, str(BASE_DIR / "analysis_lib"))
        from step11_kshape_clustering import run_kshape_clustering
        result = run_kshape_clustering(
            fitted_raster_path=payload.get("raster_path", str(workspace_dir / "landtrendr" / "NBR_fitted.tif")),
            output_dir=str(workspace_dir / "kshape_output"),
            n_clusters=payload.get("n_clusters"),
            max_clusters=payload.get("max_clusters", 8),
            max_samples=payload.get("max_samples", 5000),
            mask_raster_path=payload.get("mask_path"),
        )
        return result
    except Exception as e:
        return {"status": "error", "message": str(e)}

# =============================================================================
# Extended Tools — Sentinel-1 SAR Cross-Validation
# =============================================================================
@app.post("/api/pipeline/sar")
async def run_sar_validation(payload: dict):
    """Validate LandTrendr results with Sentinel-1 SAR."""
    try:
        sys.path.insert(0, str(BASE_DIR / "gee_lib"))
        from sar_detection import sar_validate_landtrendr
        result = sar_validate_landtrendr(
            yod_raster_path=payload.get("yod_path", str(workspace_dir / "landtrendr" / "yod_map.tif")),
            output_dir=str(workspace_dir / "sar_output"),
            aoi_geojson=payload.get("aoi_geojson"),
            year_start=payload.get("year_start", 2014),
            year_end=payload.get("year_end", 2024),
        )
        return {"status": "ok", "result": result}
    except Exception as e:
        return {"status": "error", "message": str(e)}
@app.get("/api/results/export")
async def export_results():
    """Package all workspace outputs into a zip for download."""
    import io as _io
    buf = _io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in workspace_dir.rglob("*"):
            if f.is_file() and '__pycache__' not in str(f):
                zf.write(f, f.relative_to(workspace_dir))
    buf.seek(0)
    from fastapi.responses import StreamingResponse
    return StreamingResponse(buf, media_type="application/zip",
                             headers={"Content-Disposition": "attachment; filename=eco_toolbox_results.zip"})

# =============================================================================
# Settings — language, directories, preferences
# =============================================================================
SETTINGS_FILE = workspace_dir / "settings.json"

DEFAULT_SETTINGS = {
    "language": "en",
    "workspace_dir": str(workspace_dir),
    "input_rasters_dir": str(workspace_dir / "outputs"),
    "landtrendr_dir": str(workspace_dir / "landtrendr"),
    "output_dir": str(workspace_dir / "analysis_output"),
    "aoi_dir": str(workspace_dir / "aoi"),
    "samples_dir": str(workspace_dir / "samples"),
}

def _load_settings() -> dict:
    if SETTINGS_FILE.exists():
        try:
            return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return dict(DEFAULT_SETTINGS)

def _save_settings(s: dict):
    SETTINGS_FILE.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")


@app.get("/api/settings")
async def get_settings():
    return _load_settings()


@app.post("/api/settings")
async def update_settings(payload: dict):
    current = _load_settings()
    for key in DEFAULT_SETTINGS:
        if key in payload:
            current[key] = payload[key]
            # Create directory if it's a path setting
            if key.endswith("_dir") and current[key]:
                Path(current[key]).mkdir(parents=True, exist_ok=True)
    _save_settings(current)
    return current


@app.post("/api/settings/browse")
async def browse_folder(payload: dict = {}):
    """Return potential workspace subdirectories for the user to pick from.
    In a full desktop app this would open a native folder dialog;
    here we return available paths under workspace."""
    root = Path(payload.get("root", str(workspace_dir)))
    dirs = []
    if root.exists():
        dirs = [{"name": d.name, "path": str(d)} for d in root.iterdir() if d.is_dir()
                and not d.name.startswith(".") and not d.name.startswith("__")]
    return {"root": str(root), "subdirs": dirs}

# =============================================================================
# Mount static (must be last)
# =============================================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8765, reload=True)
