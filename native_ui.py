"""
eco_toolbox v2 — Native Qt Desktop Application
================================================
Pure native desktop UI using PySide6 + matplotlib.
Zero browser dependency. Zero HTML/CSS/JS.

QGIS-style dark theme with dockable panels, interactive map canvas,
and native dialog boxes.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

# ── Qt imports ──
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QMenuBar, QStatusBar, QDockWidget,
    QTreeWidget, QTreeWidgetItem, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QTextEdit, QDialog, QDialogButtonBox,
    QFormLayout, QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox,
    QCheckBox, QFileDialog, QMessageBox, QTabWidget, QGroupBox,
    QScrollArea, QSplitter, QFrame, QListWidget, QListWidgetItem,
    QProgressBar, QRadioButton, QButtonGroup, QTextBrowser,
)
from PySide6.QtCore import Qt, QTimer, Signal, QThread, QUrl
from PySide6.QtGui import QAction, QFont, QColor, QPalette, QIcon, QTextCursor

# ── Matplotlib map canvas ──
import matplotlib
matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
import numpy as np

# ── API base URL ──
API_PORT = 8765
API = f"http://127.0.0.1:{API_PORT}"


# =============================================================================
# QGIS Dark Theme Stylesheet
# =============================================================================
QSS = """
QMainWindow, QDialog {
    background-color: #1e1e1e;
    color: #dcdcdc;
}
QMenuBar {
    background-color: #1a1a1a;
    color: #dcdcdc;
    border-bottom: 1px solid #454545;
    padding: 2px 0;
}
QMenuBar::item {
    padding: 4px 10px;
    background: transparent;
    border-radius: 3px;
}
QMenuBar::item:selected {
    background-color: #3a3a3a;
}
QMenu {
    background-color: #2d2d2d;
    color: #dcdcdc;
    border: 1px solid #454545;
}
QMenu::item:selected {
    background-color: #4a86e8;
}
QDockWidget {
    background-color: #2d2d2d;
    color: #dcdcdc;
    titlebar-close-icon: none;
    titlebar-normal-icon: none;
    border: 1px solid #454545;
}
QDockWidget::title {
    background-color: #1a1a1a;
    padding: 4px 8px;
    border-bottom: 1px solid #454545;
    font-weight: bold;
    font-size: 12px;
    color: #4a86e8;
}
QTreeWidget {
    background-color: #2d2d2d;
    color: #dcdcdc;
    border: none;
    alternate-background-color: #323232;
    outline: none;
}
QTreeWidget::item {
    padding: 3px 6px;
    border-radius: 2px;
}
QTreeWidget::item:hover {
    background-color: #3a3a3a;
}
QTreeWidget::item:selected {
    background-color: rgba(74,134,232,0.25);
    color: #fff;
}
QTreeWidget::branch {
    background-color: #2d2d2d;
}
QStatusBar {
    background-color: #1a1a1a;
    color: #999;
    border-top: 1px solid #454545;
    font-size: 11px;
}
QPushButton {
    background-color: #3c3c3c;
    color: #dcdcdc;
    border: 1px solid #555;
    padding: 6px 16px;
    border-radius: 3px;
    font-size: 12px;
}
QPushButton:hover {
    background-color: #4a4a4a;
    border-color: #666;
}
QPushButton:pressed {
    background-color: #333;
}
QPushButton#btnPrimary {
    background-color: #4a86e8;
    color: #fff;
    border-color: #4a86e8;
}
QPushButton#btnPrimary:hover {
    background-color: #5a96f8;
}
QPushButton#btnSuccess {
    background-color: #4caf50;
    color: #fff;
    border-color: #388e3c;
}
QPushButton#btnWarn {
    background-color: #ff9800;
    color: #fff;
    border-color: #e65100;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QTextBrowser {
    background-color: #3c3c3c;
    color: #dcdcdc;
    border: 1px solid #555;
    border-radius: 3px;
    padding: 5px 8px;
    font-size: 12px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {
    border-color: #4a86e8;
}
QComboBox::drop-down {
    border: none;
    background-color: #3c3c3c;
}
QComboBox QAbstractItemView {
    background-color: #2d2d2d;
    color: #dcdcdc;
    selection-background-color: #4a86e8;
}
QLabel {
    color: #dcdcdc;
    font-size: 12px;
}
QGroupBox {
    color: #dcdcdc;
    border: 1px solid #454545;
    border-radius: 4px;
    margin-top: 12px;
    padding-top: 16px;
    font-weight: bold;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 6px;
}
QCheckBox {
    color: #dcdcdc;
    spacing: 6px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #555;
    border-radius: 2px;
    background-color: #3c3c3c;
}
QCheckBox::indicator:checked {
    background-color: #4a86e8;
    border-color: #4a86e8;
}
QScrollBar:vertical {
    background-color: #2d2d2d;
    width: 10px;
    border: none;
}
QScrollBar::handle:vertical {
    background-color: #555;
    border-radius: 5px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background-color: #666;
}
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QTabWidget::pane {
    background-color: #2d2d2d;
    border: 1px solid #454545;
}
QTabBar::tab {
    background-color: #252525;
    color: #999;
    padding: 6px 14px;
    border: 1px solid #454545;
    border-bottom: none;
    border-top-left-radius: 3px;
    border-top-right-radius: 3px;
}
QTabBar::tab:selected {
    background-color: #2d2d2d;
    color: #dcdcdc;
    border-bottom: 2px solid #4a86e8;
}
QProgressBar {
    background-color: #3c3c3c;
    border: 1px solid #555;
    border-radius: 3px;
    text-align: center;
    color: #dcdcdc;
}
QProgressBar::chunk {
    background-color: #4a86e8;
    border-radius: 2px;
}
QFrame#separator {
    background-color: #454545;
    max-height: 1px;
}
QSplitter::handle {
    background-color: #454545;
    width: 2px;
}
"""

# =============================================================================
# Map Canvas — OSM / Esri Satellite tiles via contextily
# Middle-click drag to pan, scroll wheel to zoom (debounced tile loading)
# =============================================================================
class MapCanvas(FigureCanvasQTAgg):
    """Interactive map: OSM/Esri tiles, middle-click pan, scroll zoom."""

    BASEMAPS = {}

    def __init__(self, parent=None, dpi=100):
        self.fig = Figure(facecolor='#1e1e1e')
        self.ax = self.fig.add_subplot(111)
        self.ax.set_facecolor('#252525')
        super().__init__(self.fig)
        self.setParent(parent)
        from PySide6.QtWidgets import QSizePolicy
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.updateGeometry()
        self._dragging = False
        self._drag_start = (0.0, 0.0)
        self._xlim_start = (0.0, 0.0)
        self._ylim_start = (0.0, 0.0)
        self._last_draw = 0.0
        self._tile_img = None
        self._current_basemap = "osm"
        self._has_tiles = False
        self._loading = False          # prevent concurrent tile loads
        self._pending_tiles = False    # tiles need refresh after current load
        self._try_load_tiles()
        self._init_map()
        self._connect_events()

    def _try_load_tiles(self):
        """Detect contextily availability and configure basemap sources."""
        try:
            import contextily as ctx
            self._has_tiles = True
            self.BASEMAPS["osm"] = ("OpenStreetMap", ctx.providers.OpenStreetMap.Mapnik)
            self.BASEMAPS["esri_sat"] = ("Esri Satellite", ctx.providers.Esri.WorldImagery)
        except ImportError:
            self._has_tiles = False

    def _init_map(self):
        """Draw initial map view with tiles or dark fallback."""
        self.ax.clear()
        self.ax.set_facecolor('#252525')
        self.ax.set_xlim(113.67, 113.77)
        self.ax.set_ylim(24.51, 24.59)
        self._tile_img = None
        self._add_tiles()
        from matplotlib.patches import Rectangle
        aoi = Rectangle((113.68, 24.515), 0.08, 0.07, linewidth=2,
                         edgecolor='#ff6d00', facecolor='none', linestyle='--')
        self.ax.add_patch(aoi)
        self.ax.set_xlabel('Longitude', color='#999')
        self.ax.set_ylabel('Latitude', color='#999')
        self.ax.set_title('Dabaoshan  (middle-drag=pan, scroll=zoom)',
                          color='#dcdcdc', fontsize=11, fontweight='bold')
        self.ax.tick_params(colors='#999', labelsize=9)
        for spine in self.ax.spines.values():
            spine.set_color('#555')
        self.fig.tight_layout()
        self.draw_idle()

    def _add_tiles(self):
        """Add current basemap tiles (non-blocking, fail-safe)."""
        if not self._has_tiles or self._loading:
            self._pending_tiles = True
            return False
        self._loading = True
        self._pending_tiles = False
        try:
            import contextily as ctx
            from PySide6.QtCore import QTimer
            src = self.BASEMAPS[self._current_basemap][1]
            zoom = self._zoom_for_extent(abs(self.ax.get_xlim()[1] - self.ax.get_xlim()[0]))
            if self._tile_img is not None:
                try:
                    self._tile_img.remove()
                except Exception:
                    pass
                self._tile_img = None
            # Use reset_extent=True so contextily manages the axis correctly
            self._tile_img = ctx.add_basemap(
                self.ax, crs='EPSG:4326', source=src, zoom=zoom,
                attribution=False, reset_extent=True)
            self.draw_idle()
            # Process any pending tile request after a delay
            if self._pending_tiles:
                QTimer.singleShot(300, self._add_tiles)
            return True
        except Exception as e:
            # Network error, SSL error, timeout — silently ignore
            pass
        finally:
            self._loading = False
        return False

    @staticmethod
    def _zoom_for_extent(extent_deg):
        if extent_deg > 1.0:   return 8
        if extent_deg > 0.5:   return 10
        if extent_deg > 0.2:   return 11
        if extent_deg > 0.1:   return 12
        if extent_deg > 0.05:  return 13
        if extent_deg > 0.02:  return 14
        if extent_deg > 0.01:  return 15
        return 16

    def toggle_basemap(self):
        if not self._has_tiles:
            return None
        self._current_basemap = "esri_sat" if self._current_basemap == "osm" else "osm"
        self._add_tiles()
        name = self.BASEMAPS[self._current_basemap][0]
        self.ax.set_title(f'Dabaoshan — {name}  (middle-drag=pan, scroll=zoom)',
                          color='#dcdcdc', fontsize=11, fontweight='bold')
        self.draw_idle()
        return name

    def _connect_events(self):
        self.mpl_connect('button_press_event', self._on_press)
        self.mpl_connect('button_release_event', self._on_release)
        self.mpl_connect('motion_notify_event', self._on_motion)
        self.mpl_connect('scroll_event', self._on_scroll)

    def _on_press(self, event):
        if event.button == 2 and event.xdata is not None and event.ydata is not None:
            self._dragging = True
            self._drag_start = (event.xdata, event.ydata)
            self._xlim_start = self.ax.get_xlim()
            self._ylim_start = self.ax.get_ylim()

    def _on_release(self, event):
        if event.button == 2 and self._dragging:
            self._dragging = False
            self._schedule_tile_refresh()

    def _on_motion(self, event):
        if not self._dragging or event.xdata is None or event.ydata is None:
            return
        import time
        now = time.time()
        if now - self._last_draw < 0.04:
            return
        self._last_draw = now
        dx = self._drag_start[0] - event.xdata
        dy = self._drag_start[1] - event.ydata
        self.ax.set_xlim(self._xlim_start[0] + dx, self._xlim_start[1] + dx)
        self.ax.set_ylim(self._ylim_start[0] + dy, self._ylim_start[1] + dy)
        self.draw_idle()

    def _on_scroll(self, event):
        if event.xdata is None or event.ydata is None:
            return
        factor = 0.82 if event.button == 'up' else 1.22
        xlim = self.ax.get_xlim()
        ylim = self.ax.get_ylim()
        cx, cy = event.xdata, event.ydata
        new_w = (xlim[1] - xlim[0]) * factor
        new_h = (ylim[1] - ylim[0]) * factor
        self.ax.set_xlim(cx - new_w / 2, cx + new_w / 2)
        self.ax.set_ylim(cy - new_h / 2, cy + new_h / 2)
        self.draw_idle()
        self._schedule_tile_refresh()

    # ── Debounced tile refresh (via QTimer, non-blocking) ──
    _tile_timer = None

    def _schedule_tile_refresh(self):
        """Schedule a tile reload after 200ms of inactivity."""
        from PySide6.QtCore import QTimer
        if self._tile_timer is not None:
            self._tile_timer.stop()
        self._tile_timer = QTimer(self)
        self._tile_timer.setSingleShot(True)
        self._tile_timer.timeout.connect(self._add_tiles)
        self._tile_timer.start(200)

    def plot_aoi(self, coords=None):
        if coords is None:
            coords = [(113.68, 24.515), (113.76, 24.515), (113.76, 24.585), (113.68, 24.585)]
        xs, ys = zip(*coords)
        from matplotlib.patches import Polygon
        self.ax.add_patch(Polygon(list(zip(xs, ys)), linewidth=2, edgecolor='#ff6d00',
                                   facecolor='rgba(255,109,0,0.15)'))
        self.draw_idle()

    def plot_samples(self, points=None, labels=None):
        if points is None:
            return
        colors = {1: '#2196f3', 2: '#f44336', 3: '#795548', 4: '#4caf50', 5: '#2e7d32'}
        for cls_val, cls_pts in points.items():
            if cls_pts:
                xs, ys = zip(*cls_pts)
                self.ax.scatter(xs, ys, c=colors.get(cls_val, '#fff'),
                                s=20, alpha=0.8, edgecolors='#fff', linewidth=0.5,
                                label=labels.get(cls_val, f'Class {cls_val}'))
        self.ax.legend(loc='upper right', fontsize=8, facecolor='#2d2d2d',
                        edgecolor='#555', labelcolor='#dcdcdc')
        self.draw_idle()


# =============================================================================
# Console Widget
# =============================================================================
class ConsoleWidget(QTextEdit):
    """Dark-themed console output with timestamp."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(QFont("Consolas", 10))
        self.setStyleSheet("""
            QTextEdit {
                background-color: #1a1a1a;
                color: #a0d0a0;
                border: none;
                font-family: Consolas, monospace;
                font-size: 10px;
            }
        """)

    def log(self, msg, level='info'):
        t = datetime.now().strftime('%H:%M:%S')
        color = {'info': '#a0d0a0', 'warn': '#ffb74d', 'err': '#ef5350'}.get(level, '#a0d0a0')
        self.append(f'<span style="color:#888">[{t}]</span> <span style="color:{color}">{msg}</span>')
        self.moveCursor(QTextCursor.End)


# =============================================================================
# API helper
# =============================================================================
def api_get(path):
    try:
        r = urllib.request.urlopen(f"{API}{path}", timeout=5)
        return json.loads(r.read())
    except Exception as e:
        return {"error": str(e)}

def api_post(path, data=None):
    try:
        req = urllib.request.Request(f"{API}{path}",
            data=json.dumps(data or {}).encode(),
            headers={'Content-Type': 'application/json'},
            method='POST')
        r = urllib.request.urlopen(req, timeout=10)
        return json.loads(r.read())
    except Exception as e:
        return {"error": str(e)}


# =============================================================================
# Dialogs
# =============================================================================
class WizardDialog(QDialog):
    """Startup wizard: choose local rasters or GEE classification."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Project Wizard — Select Data Source")
        self.setMinimumWidth(500)
        self.choice = None
        self._setup()

    def _setup(self):
        layout = QVBoxLayout(self)
        title = QLabel("Welcome to eco_toolbox v2\nChoose your data source:")
        title.setStyleSheet("font-size:14px;font-weight:bold;color:#4a86e8")
        layout.addWidget(title)

        btn_local = QPushButton("\n💻  I have LULC rasters\nImport GeoTIFF from ENVI/ArcGIS/QGIS → offline analysis\n")
        btn_local.setObjectName("btnPrimary")
        btn_local.setMinimumHeight(80)
        btn_local.clicked.connect(lambda: self._choose('local'))

        btn_gee = QPushButton("\n🛰  I need GEE classification\nOnline SVM auto-classify Landsat/Sentinel-2\n")
        btn_gee.setObjectName("btnSuccess")
        btn_gee.setMinimumHeight(80)
        btn_gee.clicked.connect(lambda: self._choose('gee'))

        layout.addWidget(btn_local)
        layout.addWidget(btn_gee)
        layout.addWidget(QLabel("Tip: If you already classified in ENVI/ArcGIS Pro, choose 'I have rasters' for full offline analysis."))

    def _choose(self, c):
        self.choice = c
        self.accept()


class GEEDialog(QDialog):
    """Simplified GEE SVM: kernel, gamma, cost only."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GEE SVM Classification")
        self.setMinimumWidth(480)
        self._setup()

    def _setup(self):
        layout = QFormLayout(self)
        self.mode = QComboBox()
        self.mode.addItems(["Landsat (L7/L8/L9, 30m)", "Sentinel-2 (10m, 2018+)"])
        layout.addRow("Sensor:", self.mode)

        self.yr_start = QSpinBox(); self.yr_start.setRange(1984, 2025); self.yr_start.setValue(2000)
        self.yr_end = QSpinBox(); self.yr_end.setRange(1984, 2025); self.yr_end.setValue(2024)
        row = QHBoxLayout(); row.addWidget(self.yr_start); row.addWidget(QLabel("–")); row.addWidget(self.yr_end)
        layout.addRow("Year range:", row)

        self.kernel = QComboBox()
        self.kernel.addItems(["RBF (recommended)", "LINEAR", "POLY"])
        layout.addRow("Kernel:", self.kernel)

        self.gamma = QDoubleSpinBox(); self.gamma.setRange(0.01, 100); self.gamma.setValue(1.0); self.gamma.setSingleStep(0.1)
        layout.addRow("Gamma:", self.gamma)
        self.cost = QDoubleSpinBox(); self.cost.setRange(1, 10000); self.cost.setValue(100)
        layout.addRow("Cost:", self.cost)

        self.project_id = QLineEdit(); self.project_id.setPlaceholderText("your-gcp-project-id")
        layout.addRow("GEE Project:", self.project_id)

        btn = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn.accepted.connect(self.accept); btn.rejected.connect(self.reject)
        layout.addRow(btn)

    def get_params(self):
        return {
            "mode": "landsat" if "Landsat" in self.mode.currentText() else "sentinel2",
            "start_year": self.yr_start.value(),
            "end_year": self.yr_end.value(),
            "kernel": self.kernel.currentText().split()[0],
            "gamma": self.gamma.value(),
            "cost": self.cost.value(),
            "project_id": self.project_id.text(),
        }


class RasterImportDialog(QDialog):
    """Import local LULC GeoTIFF rasters."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import LULC Rasters")
        self.setMinimumWidth(500)
        self.files = []
        self._setup()

    def _setup(self):
        layout = QVBoxLayout(self)
        info = QLabel("Select LULC GeoTIFF files (named lulc_YYYY.tif).\nClasses: 1=Water 2=BuiltUp 3=Unrestored 4=Recovering 5=StableVeg")
        info.setStyleSheet("color:#999;font-size:11px")
        layout.addWidget(info)

        btn = QPushButton("Browse GeoTIFFs...")
        btn.setObjectName("btnPrimary")
        btn.clicked.connect(self._browse)
        layout.addWidget(btn)

        self.file_list = QListWidget()
        layout.addWidget(self.file_list)

        row = QHBoxLayout()
        row.addWidget(QLabel("Year start:"))
        self.yr_start = QSpinBox(); self.yr_start.setRange(1984, 2025); self.yr_start.setValue(2000); row.addWidget(self.yr_start)
        row.addWidget(QLabel("Year end:"))
        self.yr_end = QSpinBox(); self.yr_end.setRange(1984, 2025); self.yr_end.setValue(2024); row.addWidget(self.yr_end)
        layout.addLayout(row)

        btn_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn_box.accepted.connect(self.accept); btn_box.rejected.connect(self.reject)
        layout.addWidget(btn_box)

    def _browse(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select LULC GeoTIFFs", "",
                                                 "GeoTIFF (*.tif *.tiff);;All (*)")
        self.files = files
        self.file_list.clear()
        for f in files:
            self.file_list.addItem(Path(f).name)

    def get_params(self):
        return {"files": self.files, "year_start": self.yr_start.value(), "year_end": self.yr_end.value()}


class AnalysisDialog(QDialog):
    """Configure and run the 10-step analysis pipeline."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("10-Step Ecological Analysis Pipeline")
        self.setMinimumWidth(520)
        self._setup()

    def _setup(self):
        layout = QVBoxLayout(self)
        steps = [
            ("dist", "LandTrendr Disturbance"), ("class", "LULC Trends"),
            ("land", "Landscape Metrics"), ("carbon", "InVEST Carbon"),
            ("hq", "Habitat Quality"), ("sdr", "Soil Erosion"),
            ("merge", "Merge Analysis Table"), ("corr", "Correlation"),
            ("regress", "OLS Regression"), ("path", "SEM Path Analysis"),
        ]
        self.checks = {}
        for sid, name in steps:
            cb = QCheckBox(name); cb.setChecked(True)
            self.checks[sid] = cb
            layout.addWidget(cb)

        layout.addWidget(QLabel("Three-phase periods:"))
        row = QHBoxLayout()
        self.ph_d1 = QSpinBox(); self.ph_d1.setValue(2013); self.ph_d2 = QSpinBox(); self.ph_d2.setValue(2016)
        self.ph_t1 = QSpinBox(); self.ph_t1.setValue(2017); self.ph_t2 = QSpinBox(); self.ph_t2.setValue(2020)
        self.ph_c1 = QSpinBox(); self.ph_c1.setValue(2021); self.ph_c2 = QSpinBox(); self.ph_c2.setValue(2025)
        for w in [self.ph_d1, self.ph_d2, self.ph_t1, self.ph_t2, self.ph_c1, self.ph_c2]:
            w.setRange(1984, 2030)
        row.addWidget(QLabel("Deg:")); row.addWidget(self.ph_d1); row.addWidget(self.ph_d2)
        row.addWidget(QLabel("Trans:")); row.addWidget(self.ph_t1); row.addWidget(self.ph_t2)
        row.addWidget(QLabel("Cons:")); row.addWidget(self.ph_c1); row.addWidget(self.ph_c2)
        layout.addLayout(row)

        btn = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn.accepted.connect(self.accept); btn.rejected.connect(self.reject)
        layout.addWidget(btn)

    def get_selected(self):
        return [k for k, cb in self.checks.items() if cb.isChecked()]


class GWRDialog(QDialog):
    """GWR Scenario Prediction dialog."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("GWR Restoration Scenario Prediction")
        self.setMinimumWidth(450)
        self._setup()

    def _setup(self):
        layout = QFormLayout(self)
        self.model = QComboBox(); self.model.addItems(["mgwr (adaptive bisquare)", "ols (global)"])
        layout.addRow("Model:", self.model)
        self.cell = QSpinBox(); self.cell.setRange(30, 500); self.cell.setValue(100)
        layout.addRow("Cell size (m):", self.cell)
        self.zones = QTextEdit()
        self.zones.setPlainText('{"core":1.5,"buffer":1.2,"periphery":1.0}')
        self.zones.setMaximumHeight(80)
        layout.addRow("Growth zones:", self.zones)
        btn = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btn.accepted.connect(self.accept); btn.rejected.connect(self.reject)
        layout.addRow(btn)


# =============================================================================
# Main Window
# =============================================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("eco_toolbox v2 — Ecological Spatial Computing Toolbox")
        self.resize(1400, 900)
        self.setMinimumSize(1024, 680)
        self._setup_menu()
        self._setup_panels()
        self._setup_statusbar()
        self.console.log("eco_toolbox v2 initialised — Pure native Qt desktop")
        self.console.log("Dabaoshan Mining Area, Shaoguan, Guangdong (113.72°E, 24.56°N)")

        # Check server
        QTimer.singleShot(500, self._check_server)

    def _setup_menu(self):
        bar = self.menuBar()
        # Project
        m = bar.addMenu("&Project")
        m.addAction("New Project Wizard", self._show_wizard)
        m.addSeparator()
        m.addAction("Import Local Rasters...", self._import_rasters)
        m.addAction("Exit", self.close)
        # Tools
        m = bar.addMenu("&GEE")
        m.addAction("SVM Classification...", self._gee_dialog)
        # Analysis
        m = bar.addMenu("&Analysis")
        m.addAction("10-Step Pipeline...", self._analysis_dialog)
        m.addSeparator()
        m.addAction("GWR Scenario Prediction...", self._gwr_dialog)
        m.addAction("Corridor Analysis", self._run_corridor)
        m.addAction("Generate Synthetic Demo", self._run_synthetic)
        # View
        m = bar.addMenu("&View")
        m.addAction("Toggle Basemap (OSM / Esri Satellite)", self._toggle_basemap)
        # Help
        m = bar.addMenu("&Help")
        m.addAction("About", self._about)

    def _setup_panels(self):
        # ── Left Dock: Toolbox ──
        self.left_dock = QDockWidget("Toolbox", self)
        left_tabs = QTabWidget()
        # Tab 1: Tools
        tools_widget = QWidget()
        tools_layout = QVBoxLayout(tools_widget)
        tools_layout.setSpacing(4)
        btn_data = QPushButton("📂 Import Local Rasters"); btn_data.clicked.connect(self._import_rasters)
        btn_gee = QPushButton("🛰 GEE SVM Classification"); btn_gee.clicked.connect(self._gee_dialog)
        btn_analyze = QPushButton("📊 10-Step Analysis"); btn_analyze.setObjectName("btnPrimary")
        btn_analyze.clicked.connect(self._analysis_dialog)
        btn_gwr = QPushButton("📈 GWR Scenario Prediction"); btn_gwr.clicked.connect(self._gwr_dialog)
        btn_cor = QPushButton("🔗 Corridor Analysis"); btn_cor.clicked.connect(self._run_corridor)
        btn_syn = QPushButton("🧪 Synthetic Demo"); btn_syn.clicked.connect(self._run_synthetic)
        for b in [btn_data, btn_gee, btn_analyze, btn_gwr, btn_cor, btn_syn]:
            tools_layout.addWidget(b)
        tools_layout.addStretch()
        left_tabs.addTab(tools_widget, "Tools")

        # Tab 2: Layers
        layers_widget = QWidget()
        layers_layout = QVBoxLayout(layers_widget)
        self.layer_tree = QTreeWidget()
        self.layer_tree.setHeaderHidden(True)
        base = QTreeWidgetItem(["Base Maps"])
        QTreeWidgetItem(base, ["OpenStreetMap"])
        QTreeWidgetItem(base, ["Esri Satellite"])
        aoi = QTreeWidgetItem(["AOI Boundary"])
        self.layer_tree.addTopLevelItem(base)
        self.layer_tree.addTopLevelItem(aoi)
        layers_layout.addWidget(self.layer_tree)
        left_tabs.addTab(layers_widget, "Layers")

        self.left_dock.setWidget(left_tabs)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.left_dock)

        # ── Center: Map ──
        map_widget = QWidget()
        map_layout = QVBoxLayout(map_widget)
        map_layout.setContentsMargins(0, 0, 0, 0)
        map_layout.setSpacing(0)

        # Basemap toggle bar
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 2, 4, 2)
        self._basemap_label = QLabel("Basemap: OpenStreetMap")
        self._basemap_label.setStyleSheet("color:#999;font-size:10px;")
        bar.addWidget(self._basemap_label)
        bar.addStretch()
        btn_toggle = QPushButton("Toggle: OSM / Esri Satellite")
        btn_toggle.setFixedHeight(24)
        btn_toggle.clicked.connect(self._toggle_basemap)
        bar.addWidget(btn_toggle)
        bar_widget = QWidget()
        bar_widget.setLayout(bar)
        bar_widget.setStyleSheet("background-color:#252525;border-bottom:1px solid #454545;")
        map_layout.addWidget(bar_widget)

        self.map_canvas = MapCanvas(self)
        map_layout.addWidget(self.map_canvas)
        self.setCentralWidget(map_widget)

        # ── Right Dock: Processing ──
        self.right_dock = QDockWidget("Processing Log", self)
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(4, 4, 4, 4)
        right_layout.setSpacing(4)

        step_label = QLabel("Steps")
        step_label.setStyleSheet("font-weight:bold;color:#4a86e8;font-size:12px")
        right_layout.addWidget(step_label)
        self.step_tree = QTreeWidget()
        self.step_tree.setHeaderHidden(True)
        steps = [
            "0: Project Ready", "1: Data Input", "2: LandTrendr Disturbance",
            "3: LULC Trends", "4: Landscape Metrics", "5: InVEST Estimation",
            "6: Statistical Coupling", "7: Extended Analysis"
        ]
        for s in steps:
            item = QTreeWidgetItem([s])
            item.setFlags(item.flags() & ~Qt.ItemIsSelectable)
            self.step_tree.addTopLevelItem(item)
        right_layout.addWidget(self.step_tree)

        right_layout.addWidget(QLabel("Console"))
        self.console = ConsoleWidget()
        right_layout.addWidget(self.console, 1)

        self.right_dock.setWidget(right_widget)
        self.addDockWidget(Qt.RightDockWidgetArea, self.right_dock)

    def _setup_statusbar(self):
        sb = self.statusBar()
        self.sb_coords = QLabel("  Lon: -,  Lat: -")
        self.sb_mode = QLabel("Mode: ready")
        self.sb_status = QLabel("Server: checking...")
        sb.addWidget(self.sb_coords)
        sb.addWidget(self.sb_mode)
        sb.addPermanentWidget(self.sb_status)
        # Connect map click for coordinates
        self.map_canvas.mpl_connect('motion_notify_event', self._on_map_hover)

    def _on_map_hover(self, event):
        if event.xdata and event.ydata:
            self.sb_coords.setText(f"  Lon: {event.xdata:.4f},  Lat: {event.ydata:.4f}")

    # ── Actions ──
    def _check_server(self):
        r = api_get("/api/status")
        if "error" not in r:
            self.sb_status.setText("Server: online")
            self.console.log("Backend server online", 'info')
        else:
            self.sb_status.setText("Server: offline")
            self.console.log("Backend server offline", 'err')

    def _show_wizard(self):
        dlg = WizardDialog(self)
        if dlg.exec() == QDialog.Accepted and dlg.choice:
            self.sb_mode.setText(f"Mode: {dlg.choice}")
            self.console.log(f"Selected: {dlg.choice} mode", 'info')
            if dlg.choice == 'local':
                self._import_rasters()
            else:
                self._gee_dialog()

    def _import_rasters(self):
        dlg = RasterImportDialog(self)
        if dlg.exec() == QDialog.Accepted:
            p = dlg.get_params()
            self.console.log(f"Importing {len(p['files'])} rasters...", 'info')
            # Upload via multipart
            try:
                import urllib.request
                boundary = '----eco_toolbox_boundary'
                body = b''
                for fp in p['files']:
                    name = Path(fp).name
                    body += f'--{boundary}\r\n'.encode()
                    body += f'Content-Disposition: form-data; name="rasters"; filename="{name}"\r\n'.encode()
                    body += b'Content-Type: application/octet-stream\r\n\r\n'
                    body += Path(fp).read_bytes()
                    body += b'\r\n'
                body += f'--{boundary}\r\n'.encode()
                body += b'Content-Disposition: form-data; name="year_start"\r\n\r\n'
                body += str(p['year_start']).encode() + b'\r\n'
                body += f'--{boundary}\r\n'.encode()
                body += b'Content-Disposition: form-data; name="year_end"\r\n\r\n'
                body += str(p['year_end']).encode() + b'\r\n'
                body += f'--{boundary}--\r\n'.encode()

                req = urllib.request.Request(f"{API}/api/raster/upload",
                    data=body, method='POST')
                req.add_header('Content-Type', f'multipart/form-data; boundary={boundary}')
                r = json.loads(urllib.request.urlopen(req, timeout=30).read())
                self.console.log(f"Uploaded: {r.get('message','?')}", 'info')
                self.sb_mode.setText("Mode: Local rasters — offline ready")
            except Exception as e:
                self.console.log(f"Upload failed: {e}", 'err')

    def _gee_dialog(self):
        dlg = GEEDialog(self)
        if dlg.exec() == QDialog.Accepted:
            params = dlg.get_params()
            self.console.log(f"GEE SVM: kernel={params['kernel']} gamma={params['gamma']} cost={params['cost']}", 'info')
            r = api_post("/api/classify/start", params)
            if "task_id" in r:
                self.console.log(f"Task started: {r['task_id']}", 'info')
                self.sb_mode.setText("Mode: GEE online")
            else:
                self.console.log(f"Error: {r.get('message','?')}", 'err')

    def _analysis_dialog(self):
        dlg = AnalysisDialog(self)
        if dlg.exec() == QDialog.Accepted:
            steps = dlg.get_selected()
            self.console.log(f"Running {len(steps)} steps: {', '.join(steps)}", 'info')
            r = api_post("/api/config/generate", {"steps": steps})
            r = api_post("/api/analysis/start", {"steps": steps})
            if "task_id" in r:
                self.console.log(f"Analysis started: {r['task_id']}", 'info')

    def _gwr_dialog(self):
        dlg = GWRDialog(self)
        if dlg.exec() == QDialog.Accepted:
            try:
                zones = json.loads(dlg.zones.toPlainText())
            except json.JSONDecodeError:
                QMessageBox.warning(self, "Error", "Invalid JSON for growth zones")
                return
            params = {
                "model": "mgwr" if "mgwr" in dlg.model.currentText() else "ols",
                "cell_size": dlg.cell.value(),
                "zones": zones,
            }
            self.console.log("Running GWR scenario prediction...", 'info')
            r = api_post("/api/pipeline/gwr", params)
            if r.get("status") == "ok":
                self.console.log(f"GWR: {r.get('summary','')[:120]}", 'info')
            else:
                self.console.log(f"GWR: {r.get('message','?')}", 'warn')

    def _run_corridor(self):
        self.console.log("Running corridor analysis...", 'info')
        r = api_post("/api/pipeline/corridor", {"resistance": "lulc", "min_area": 5, "max_dist": 5000})
        self.console.log(f"Corridor: {r.get('summary','')[:150]}", 'info')

    def _run_synthetic(self):
        self.console.log("Generating synthetic demo data...", 'info')
        r = api_post("/api/pipeline/synthetic")
        if r.get("status") == "ok":
            self.console.log(f"Generated {len(r.get('files',[]))} files at {r.get('path','')}", 'info')
        else:
            self.console.log(f"Error: {r.get('message','?')}", 'err')

    def _toggle_basemap(self):
        name = self.map_canvas.toggle_basemap()
        if name:
            self._basemap_label.setText(f"Basemap: {name}")

    def _about(self):
        QMessageBox.about(self, "About eco_toolbox v2",
            "eco_toolbox v2 — Ecological Spatial Computing Toolbox\n\n"
            "Native Qt Desktop Application\n"
            "Zero browser dependency\n\n"
            "Dual-entry GIS ecological research pipeline:\n"
            "  • Local raster import (ENVI/ArcGIS/QGIS)\n"
            "  • GEE SVM classification\n"
            "  • 10-step analysis (LandTrendr → InVEST → SEM)\n"
            "  • GWR scenario prediction\n"
            "  • Ecological corridor analysis\n")


# =============================================================================
# Entry point
# =============================================================================
def _start_backend(port: int):
    """Start FastAPI server in a background thread."""
    if getattr(sys, 'frozen', False):
        root = Path(sys._MEIPASS)
    else:
        root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "analysis_lib"))
    sys.path.insert(0, str(root / "backend"))
    import uvicorn
    from backend.main import app
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def run_native(port: int = 8765):
    """Launch the native Qt desktop application (starts backend automatically)."""
    global API_PORT, API
    API_PORT = port
    API = f"http://127.0.0.1:{port}"

    # Start backend in background
    t = threading.Thread(target=_start_backend, args=(port,), daemon=True)
    t.start()
    time.sleep(2)  # Let server start

    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(QSS)

    # Dark palette
    p = QPalette()
    p.setColor(QPalette.Window, QColor(30, 30, 30))
    p.setColor(QPalette.WindowText, QColor(220, 220, 220))
    p.setColor(QPalette.Base, QColor(45, 45, 45))
    p.setColor(QPalette.Text, QColor(220, 220, 220))
    p.setColor(QPalette.Button, QColor(60, 60, 60))
    p.setColor(QPalette.ButtonText, QColor(220, 220, 220))
    p.setColor(QPalette.Highlight, QColor(74, 134, 232))
    p.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    app.setPalette(p)

    window = MainWindow()
    window.show()
    sys.exit(app.exec())
