"""
eco_toolbox Analysis Bridge ── wraps analysis_lib/ scripts
=====================================================================
Provides a clean API for the web backend to run ecological analysis
steps (1-10) from the locally bundled analysis_lib/ directory.

Usage from backend:
    from services.analysis_bridge import run_step
    result = run_step("class", config_dict)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# ── Path setup ──
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # eco_toolbox/
sys.path.insert(0, str(BASE_DIR / "analysis_lib"))         # for "from _utils import ..."

# ── Step module mapping ──
STEP_MODULES = {
    "dist": "step1_landtrendr_disturbance",
    "class": "step2_lulc_trends",
    "land": "step3_landscape_metrics",
    "carbon": "step4_invest_carbon",
    "hq": "step5_invest_habitat_quality",
    "sdr": "step6_invest_sdr",
    "merge": "step7_merge_analysis",
    "corr": "step8_correlation",
    "regress": "step9_regression",
    "path": "step10_path_analysis",
    "kshape": "step11_kshape_clustering",
    "fitted": "fitted_ts",
    "gwr": "gwr_pipeline",
    "corridor": "corridor_analysis",
}

STEP_INFO = {
    "dist": {
        "name": "LandTrendr 扰动统计分析",
        "desc": "从GEE导出的YOD/MAG/DUR/MPY栅格中提取扰动像元，按年统计面积、强度、持续时间。",
        "input": "gee_export/YOD_*.tif, MAG_*.tif, DUR_*.tif, MPY_*.tif",
        "output": "summary_statistics.csv + 16 figures",
        "review": "检查扰动面积时间趋势是否合理，确认YOD窗口内检测到了扰动像元",
    },
    "class": {
        "name": "LULC 分类面积趋势",
        "desc": "读取多年LULC分类栅格，计算每类面积及占比，生成首末年转移矩阵。",
        "input": "lulc_{year}.tif (多年分类图)",
        "output": "lulc_area_trends.csv + transition_matrix",
        "review": "确认总面积为15.10 km²（大宝山），检查类别面积变化趋势是否合理",
    },
    "land": {
        "name": "景观格局指数",
        "desc": "PyLandStats计算：NP/PD/LPI/ED/LSI/SHDI/CONTAG/MESH逐年变化。",
        "input": "lulc_{year}.tif",
        "output": "landscape_metrics.csv + class_metrics.csv",
        "review": "SHDI上升=破碎化加剧，CONTAG下降=连通性降低",
    },
    "carbon": {
        "name": "InVEST 碳储量估算",
        "desc": "面积×碳库密度（地上/地下/土壤/枯死），估算总碳储量和碳密度。",
        "input": "lulc_area_trends.csv + carbon_pools",
        "output": "carbon_summary.csv",
        "review": "碳储量应在退化期下降、恢复期回升。检查总量量级（~2M Mg）",
    },
    "hq": {
        "name": "InVEST 生境质量",
        "desc": "生境适宜度加权，扣除人为威胁（建筑/裸地）的退化因子。",
        "input": "lulc_area_trends.csv + habitat_scores",
        "output": "habitat_quality_summary.csv",
        "review": "HQ应在退化期下降，恢复期上升。检查与碳储量的相关性",
    },
    "sdr": {
        "name": "InVEST 水土流失",
        "desc": "USLE方程：R×K×LS×C×P，逐年R因子 × LULC覆盖因子。",
        "input": "lulc_area_trends.csv + R/K/LS factors",
        "output": "sdr_summary.csv",
        "review": "侵蚀量应与扰动面积正相关，植被恢复后应下降",
    },
    "merge": {
        "name": "合并分析表",
        "desc": "将前面所有步骤的CSV合并为统一的analysis_table.csv，标注三阶段标签。",
        "input": "所有前面步骤的CSV",
        "output": "analysis_table.csv",
        "review": "预览analysis_table，确认13年×37列数据完整无缺失",
    },
    "corr": {
        "name": "相关性分析",
        "desc": "Pearson + Spearman相关矩阵，FDR Benjamini-Hochberg校正，偏相关。",
        "input": "analysis_table.csv",
        "output": "corr_*.csv + partial_correlation.csv",
        "review": "Carbon×HQ应高度相关(r>0.9)，SHDI×Carbon应显著负相关",
    },
    "regress": {
        "name": "OLS 回归建模",
        "desc": "碳储量~扰动幅度+景观优势度+多样性等回归模型。",
        "input": "analysis_table.csv",
        "output": "regression_summary.csv",
        "review": "Carbon模型Adj R²应>0.7（案例=0.778），F检验p<0.05",
    },
    "path": {
        "name": "SEM 路径分析",
        "desc": "结构方程模型检验'扰动→格局→服务'因果链，Kruskal-Wallis三阶段比较。",
        "input": "analysis_table.csv",
        "output": "path_analysis_*.csv + phase_*.csv",
        "review": "MAG→Carbon β≈-0.32，SHDI→Carbon β≈-0.49，KW p<0.05",
    },
    "gwr": {
        "name": "GWR 场景预测",
        "desc": "地理加权回归预测不同恢复强度下生态系统服务的空间异质性变化。",
        "input": "analysis_table.csv + 分区增长因子",
        "output": "gwr_prediction_summary.csv + gwr_zone_breakdown.csv",
        "review": "检查各区预测值是否合理，确认空间异质性模式与恢复策略一致",
    },
    "corridor": {
        "name": "生态廊道分析",
        "desc": "基于最小成本路径识别恢复斑块间关键生态廊道，计算廊道优先级。",
        "input": "LULC 栅格 + 阻力面配置",
        "output": "corridor_network.csv",
        "review": "检查廊道数量与栖息地面积匹配，确认关键廊道空间分布合理",
    },
    "kshape": {
        "name": "K-Shape 时序聚类",
        "desc": "对逐像素拟合时序做 K-Shape 聚类（SBD距离），自动识别扰动-恢复模式（急降缓升/持续下降等）。",
        "input": "fitted_time_series.tif (NBR_fit band stack)",
        "output": "kshape_clusters.csv + kshape_cluster_map.tif + kshape_elbow.csv",
        "review": "肘部法则确定最优k，检查各类别模式是否符合生态学预期（drop_recovery/continuous_decline等）",
    },
    "fitted": {
        "name": "全时序拟合分析",
        "desc": "从 GEE 导出的 LandTrendr 拟合时序中提取逐像素趋势斜率、恢复速率、R²。",
        "input": "NBR_fit 多波段 GeoTIFF",
        "output": "NBR_trend_slope.tif + NBR_recovery_rate.tif + NBR_fitted_summary.csv",
        "review": "检查趋势斜率空间分布是否与已知扰动区一致，恢复速率是否在恢复期上升",
    },
}


def generate_config_from_ui(ui_params: dict) -> dict:
    """Translate UI parameters into Landtrendr_analysis config JSON."""
    workspace = BASE_DIR / "workspace"
    return {
        "output_dir": str(workspace / "analysis_output"),
        "crs": ui_params.get("crs", "EPSG:32649"),
        "steps": ui_params.get("steps", list(STEP_MODULES.keys())),
        "study_area": {
            "boundary_shp": str(workspace / "samples" / "aoi.shp"),
            "pixel_area_ha": 0.09,
            "raster_res_m": 30,
        },
        "landtrendr": {
            "raster_dir": str(workspace / "landtrendr"),
            "yod_raster": "yod_2009_2024.tif",
            "mag_raster": "mag_2009_2024.tif",
            "dur_raster": "dur_2009_2024.tif",
            "mpy_raster": "magperyear_2009_2024.tif",
            "yod_range": ui_params.get("yod_range", [2013, 2024]),
            "generate_figures": ui_params.get("figures", True),
        },
        "lulc": {
            "raster_dir": str(workspace / "outputs"),
            "raster_pattern": ui_params.get("raster_pattern", "lulc_{year}.tif"),
            "year_range": [ui_params.get("start_year", 2000), ui_params.get("end_year", 2024)],
            "classes": {
                "water": 1, "built_up": 2, "unrestored": 3,
                "recovering": 4, "stable_vegetation": 5,
            },
        },
        "correlation": {
            "analysis_years": [2013, 2025],
            "methods": ["pearson", "spearman"],
            "alpha": 0.05,
            "fdr_method": "fdr_bh",
        },
        "regression": {
            "models": {
                "carbon_model": {
                    "dependent": "carbon_total_Mg",
                    "explanatory": ["Mean MAG", "LPI", "SHDI"],
                },
                "hq_model": {
                    "dependent": "habitat_quality_mean",
                    "explanatory": ["Mean MAG", "MESH", "CONTAG"],
                },
                "erosion_model": {
                    "dependent": "sed_export_t_yr",
                    "explanatory": ["Area (ha)", "ED", "LPI"],
                },
            },
        },
        "path_analysis": {
            "model_spec": (
                "SHDI ~ Mean MAG\nMESH ~ Mean MAG\nCONTAG ~ Mean MAG\n"
                "carbon_total_Mg ~ SHDI + MESH + Mean MAG\n"
                "habitat_quality_mean ~ SHDI + CONTAG + Mean MAG\n"
                "sed_export_t_yr ~ SHDI + Area (ha) + Mean MAG"
            ),
            "estimator": "ML",
        },
        "phase_analysis": {
            "phases": {
                "Degradation": [2013, 2016],
                "Transition": [2017, 2020],
                "Consolidation": [2021, 2025],
            },
            "test": "kruskal_wallis",
            "variables": [
                "Area (ha)", "Mean MAG", "SHDI", "NP", "MESH",
                "carbon_total_Mg", "habitat_quality_mean", "sed_export_t_yr",
            ],
        },
    }


def run_step(step_id: str, config: dict) -> dict[str, Any]:
    """
    Execute a single analysis step by calling the corresponding script.
    Returns {"status":"ok"|"error", "step":..., "output":..., ...}
    """
    if step_id not in STEP_MODULES:
        return {"status": "error", "message": f"Unknown step: {step_id}"}

    module_name = STEP_MODULES[step_id]
    step_info = STEP_INFO.get(step_id, {})

    try:
        import importlib
        mod = importlib.import_module(module_name)

        config_path = BASE_DIR / "workspace" / "_temp_config.json"
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False))

        if hasattr(mod, "run"):
            result = mod.run(config)
        elif hasattr(mod, "main"):
            result = mod.main()
        else:
            result = {"note": f"Step {step_id} loaded but has no standard entrypoint"}

        return {
            "status": "ok",
            "step": step_id,
            "name": step_info.get("name", step_id),
            "output": result if isinstance(result, dict) else {"result": str(result)},
            "review": step_info.get("review", ""),
            "next_step": _next_step(step_id),
        }
    except ImportError as e:
        return {
            "status": "warning",
            "step": step_id,
            "message": f"Module not available: {e}. Install dependencies first.",
            "review": step_info.get("review", ""),
        }
    except Exception as e:
        return {"status": "error", "step": step_id, "message": str(e)}


def _next_step(current: str) -> str | None:
    step_order = list(STEP_MODULES.keys())
    try:
        idx = step_order.index(current)
        return step_order[idx + 1] if idx + 1 < len(step_order) else None
    except ValueError:
        return None


def get_step_review_template(step_id: str) -> dict:
    return STEP_INFO.get(step_id, {"name": step_id, "review": ""})
