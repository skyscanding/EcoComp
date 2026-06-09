# eco_toolbox v2

Ecological Spatial Computing Toolbox for disturbance-driven ecosystem services coupling analysis. Built for mining-area restoration assessment with LandTrendr, LULC classification, landscape metrics, InVEST-style modeling, and statistical coupling.

## Overview

eco_toolbox is a full-stack desktop application that integrates remote sensing, spatial analysis, and statistical modeling into a unified 10-step pipeline. It supports two data-entry paths: local raster import (offline) and Google Earth Engine SVM classification (online). All analysis runs locally in Python.

The toolbox is designed around a three-phase restoration framework: Degradation, Transition, and Consolidation. It quantifies how vegetation disturbance affects landscape pattern and ecosystem services over time.

## Key Features

- **Dual-entry workflow**: Import pre-classified LULC GeoTIFFs or run GEE Landsat/Sentinel-2 SVM classification with training samples
- **LandTrendr disturbance analysis**: YOD, magnitude, duration, and rate statistics with 16 diagnostic figures
- **LULC trend analysis**: Annual area breakdowns, transition matrices for five land cover classes
- **Landscape metrics**: Class-level and landscape-level indices via PyLandStats (SHDI, CONTAG, MESH, etc.)
- **InVEST-style ecosystem services**: Carbon storage, habitat quality, and sediment delivery ratio (USLE-based)
- **Statistical coupling**: Pearson/Spearman correlation with FDR correction, OLS multiple regression, SEM path analysis (semopy)
- **Phase comparison**: Kruskal-Wallis H-test across Degradation, Transition, and Consolidation periods
- **Extended modules**: GWR scenario prediction, corridor network analysis, K-Shape temporal clustering, fitted time series, SAR cross-validation
- **Desktop UI**: Dark-themed QGIS-style interface with Leaflet map, available as browser, native webview (pywebview), or pure Qt (PySide6)
- **Synthetic data generator**: Produces a complete Dabaoshan-mimicking dataset for pipeline testing
- **Bilingual**: English and Chinese UI

## Installation

### Prerequisites

- Python 3.10+
- pip

### Setup

```bash
git clone https://github.com/skyscanding/EcoComp.git
cd EcoComp

# Install dependencies
pip install -r requirements.txt
```

For GEE classification support, uncomment and install the Earth Engine API:

```bash
pip install earthengine-api
```

For the native Qt desktop mode:

```bash
pip install PySide6 contextily
```

For the desktop webview mode:

```bash
pip install pywebview
```

## Quick Start

```bash
# Browser mode (default)
python run.py

# Native Qt desktop (QGIS-style, zero browser)
python run.py --native

# Desktop webview window
python run.py --desktop

# Headless server only
python run.py --no-browser --port 8765
```

### First Run

1. The Project Wizard opens automatically. Choose your data source:
   - **Local rasters**: Import pre-classified GeoTIFFs named `lulc_YYYY.tif`
   - **GEE classification**: Configure SVM parameters and provide a Google Cloud project ID
2. Import an AOI boundary (GeoJSON or shapefile)
3. For GEE mode, upload training samples for Water, Built-up, Unrestored, Recovering, and Stable Vegetation classes
4. Run the 10-step analysis pipeline

### Test with Synthetic Data

From the Extended Tools panel, click "Synthetic Demo" to generate a full Dabaoshan-mimicking dataset (2000-2024). Then run the pipeline to verify all steps work correctly.

## Analysis Pipeline

| Step | Module | Description |
|------|--------|-------------|
| 1 | LandTrendr Disturbance | Annual disturbance area, magnitude, duration, intensity classification from YOD/MAG/DUR/MPY rasters |
| 2 | LULC Trends | Class area per year, transition matrices (5 classes) |
| 3 | Landscape Metrics | NP, PD, LPI, ED, LSI, SHDI, CONTAG, MESH at landscape and class levels |
| 4 | Carbon Storage | Area × pool density (above-ground, below-ground, soil, dead organic) |
| 5 | Habitat Quality | Area-weighted suitability with degradation penalty |
| 6 | Soil Erosion (SDR) | USLE model with annual R-factor variation |
| 7 | Merge Table | Unified analysis table with phase labels |
| 8 | Correlation | Pearson + Spearman with FDR Benjamini-Hochberg correction |
| 9 | OLS Regression | Multiple linear regression models for carbon, habitat quality, and erosion |
| 10 | SEM Path Analysis | Structural equation modeling: disturbance → landscape pattern → ecosystem services |

### Extended Modules

| Module | Description |
|--------|-------------|
| GWR Prediction | Zone-based spatially-varying ecosystem service scenario prediction |
| Corridor Analysis | Network-based ecological corridor identification between restoration patches |
| K-Shape Clustering | SBD-distance temporal clustering of LandTrendr fitted trajectories |
| Fitted Time Series | Per-pixel trend slope, R², and recovery rate from multi-band fitted rasters |
| SAR Validation | Sentinel-1 cross-validation of LandTrendr disturbance detections |

## Project Structure

```
eco_toolbox/
├── run.py                       # CLI launcher
├── desktop_app.py               # pywebview native window
├── native_ui.py                 # PySide6 Qt desktop app
├── config_template.json         # Full configuration reference
├── requirements.txt
├── NOTICE.md                    # Third-party attributions
├── build_exe.py / .spec / .bat  # PyInstaller build system
├── backend/
│   ├── main.py                  # FastAPI server, 50+ endpoints
│   └── services/
│       ├── analysis_bridge.py   # Step routing and config generation
│       └── gee_bridge.py        # GEE SVM orchestration
├── analysis_lib/
│   ├── _utils.py                # Shared constants, raster helpers
│   ├── master_pipeline.py       # Pipeline orchestrator
│   ├── step1_landtrendr_disturbance.py
│   ├── step2_lulc_trends.py
│   ├── step3_landscape_metrics.py
│   ├── step4_invest_carbon.py
│   ├── step5_invest_habitat_quality.py
│   ├── step6_invest_sdr.py
│   ├── step7_merge_analysis.py
│   ├── step8_correlation.py
│   ├── step9_regression.py
│   ├── step10_path_analysis.py
│   ├── step11_kshape_clustering.py
│   ├── corridor_analysis.py
│   ├── fitted_ts.py
│   ├── gwr_pipeline.py
│   └── synthetic_data.py
├── gee_lib/
│   ├── authenticate.py          # GEE one-time authentication
│   ├── cloud_mask.py            # Landsat QA + Sentinel-2 Cloud Score+
│   ├── composites.py            # Annual median composites
│   ├── indices.py               # Spectral indices + GLCM texture
│   ├── svm_classify.py          # LibSVM training with accuracy assessment
│   ├── load_samples.py          # Sample loading from GEE assets
│   ├── io_utils.py              # Export to Drive / local download
│   └── sar_detection.py         # Sentinel-1 cross-validation
└── frontend/
    └── index.html               # Leaflet SPA with dark QGIS-style UI
```

## Configuration

Copy `config_template.json` and customize it for your study area. Key sections:

- `landtrendr`: Raster filenames, disturbance detection window, intensity/severity bins, diagnostic figure toggle
- `lulc`: Raster naming pattern, year range, class codes
- `landscape`: Metric selection, neighborhood rule
- `invest_carbon`: Per-class carbon pool densities (Mg/ha)
- `invest_habitat_quality`: Half-saturation constant, habitat suitability scores
- `invest_sdr`: C-factor and P-factor per land cover class, R-factor source
- `correlation`: Analysis years, methods, significance level, FDR correction
- `regression`: Model specifications with dependent and explanatory variables
- `path_analysis`: SEM model specification string
- `phase_analysis`: Three restoration periods and Kruskal-Wallis test variables

## Build

```bash
# Full build (installs deps, runs PyInstaller)
python build_exe.py

# Quick build (skip pip install)
python build_exe.py --quick

# Clean build artifacts
python build_exe.py --clean

# Or use the batch file
build.bat
```

Output: `dist/eco_toolbox.exe` (single-file, ~400-600 MB due to bundled geospatial libraries).

## Land Cover Classification

| Code | Class | Typical Meaning |
|------|-------|-----------------|
| 1 | Water | Rivers, reservoirs, ponds |
| 2 | Built-up | Mines, roads, buildings, bare ground |
| 3 | Unrestored | Degraded land without recovery |
| 4 | Recovering | Early-stage vegetation regrowth |
| 5 | Stable Vegetation | Mature forest, grassland |

## License and Attribution

This toolbox is built upon and summarizes content from the following repositories:

- [SCAU_Landtrendr-LULC-computation](https://github.com/skyscanding/SCAU_Landtrendr-LULC-computation.git) (primary)
- [SCAU_ecosystem-service-computation](https://github.com/skyscanding/SCAU_ecosystem-service-computation.git) (primary)
- [Urban-design-and-transport-spatial-computing-toolkit](https://github.com/skyscanding/Urban-design-and-transport-_-spatial-computing-toolkit.git)

This project also incorporates code adapted from the MIT-licensed repository "Regional-ecological-time-series-monitoring-based-on-LandTrendr". See `NOTICE.md` for detailed attributions covering the LandTrendr JS generator, fitted time series analysis, K-Shape clustering, and SAR detection modules.

## Dependencies

Core: `fastapi`, `uvicorn`, `numpy`, `scipy`, `pandas`, `matplotlib`, `geopandas`, `rasterio`, `shapely`

Analysis: `pylandstats`, `pingouin`, `statsmodels`, `semopy`, `networkx`

Spatial: `mgwr`, `libpysal`

Desktop (optional): `pywebview`, `PySide6`, `contextily`

GEE (optional): `earthengine-api`
