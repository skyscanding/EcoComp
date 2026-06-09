# Third-Party Acknowledgments

## Regional-ecological-time-series-monitoring-based-on-LandTrendr

This project draws inspiration from and adapts code patterns from:

**[Regional-ecological-time-series-monitoring-based-on-LandTrendr](https://github.com/zplzmzmpl/Regional-ecological-time-series-monitoring-based-on-LandTrendr)**
- License: MIT
- Copyright (c) 2024 zplzmzmpl

### Adapted components

| eco_toolbox file | Regional source | Adaptation |
|---|---|---|
| `backend/main.py` (LandTrendr JS generator) | `01LLR_LT_GEE/change_map.js` | Ported GEE JS patterns to Python-generated script using official `users/emaprlab/public:Modules/LandTrendr.js` module |
| `analysis_lib/fitted_ts.py` | `01LLR_LT_GEE/landsatlinkr_fitted.js`, `band-spliter.ipynb` | Adapted fitted time series band-splitting and per-pixel trend computation logic |
| `analysis_lib/step11_kshape_clustering.py` | `03api-cls.ipynb` | Adapted K-Shape temporal clustering workflow (SBD distance, elbow method, pattern classification) |
| `gee_lib/sar_detection.py` | `05sar-detection.ipynb` | Adapted Sentinel-1 SAR cross-validation approach for LandTrendr disturbance maps |

### References

- **LT-GEE (eMapR)** — Justin Braaten, Zhiqiang Yang, Robert Kennedy, Oregon State University
  - Module: `users/emaprlab/public:Modules/LandTrendr.js`
  - Repository: https://github.com/eMapR/LT-GEE
  - API Documentation: https://emapr.github.io/LT-GEE/api.html

- **LandsatLinkr** — Justin Braaten
  - Module: `users/jstnbraaten/modules:landsatlinkr/landsatlinkr.js`

- **eesar-seq** — Mort Canty
  - Repository: https://github.com/mortcanty/eesarseq

- **IDL LandTrendr** — Robert E. Kennedy, Oregon State University
  - `fit_trajectory_v2.pro`, `tbcd_v2.pro` — Copyright (c) 2010, Oregon State University

### K-Shape Clustering

The K-Shape algorithm is described in:
> Paparrizos, J., & Gravano, L. (2015). k-Shape: Efficient and Accurate Clustering of Time Series. *SIGMOD 2015*.

Implementation via `tslearn` library (BSD License).

---

All adapted code is marked at the file level with source attribution and license.
