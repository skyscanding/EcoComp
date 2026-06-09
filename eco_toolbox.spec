# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for eco_toolbox v2
====================================
Build: pyinstaller eco_toolbox.spec
Output: dist/eco_toolbox.exe
"""

import sys, os
from pathlib import Path

_root = Path(SPECPATH).resolve()  # eco_toolbox/

block_cipher = None

# Collect all Python source files from sub-packages
_analysis_files = [(str(f), str(f.relative_to(_root).parent))
                   for f in _root.glob("analysis_lib/*.py")]

_gee_files = [(str(f), str(f.relative_to(_root).parent))
              for f in _root.glob("gee_lib/*.py")]

_backend_files = [(str(f), str(f.relative_to(_root).parent))
                  for f in _root.glob("backend/**/*.py")]

_services_files = [(str(f), str(f.relative_to(_root).parent))
                   for f in _root.glob("backend/services/*.py")]

_frontend_files = [('frontend/index.html', 'frontend')]
_root_files = [('desktop_app.py', '.'), ('native_ui.py', '.')]

# Merge all data files
datas = _analysis_files + _gee_files + _backend_files + _services_files + _frontend_files + _root_files

# Hidden imports that PyInstaller might miss
hiddenimports = [
    'uvicorn', 'uvicorn.loops', 'uvicorn.loops.auto', 'uvicorn.protocols',
    'uvicorn.protocols.http', 'uvicorn.lifespan', 'uvicorn.logging',
    'fastapi', 'starlette', 'anyio',
    'geopandas', 'geopandas.io', 'geopandas.tools',
    'rasterio', 'rasterio.rio',
    'shapely', 'shapely.geometry',
    'pyproj',
    'fiona',
    'pandas', 'numpy', 'scipy', 'scipy.spatial', 'scipy.spatial.transform',
    'matplotlib', 'matplotlib.backends', 'matplotlib.backends.backend_agg',
    'pylandstats', 'pingouin', 'statsmodels', 'statsmodels.api',
    'semopy', 'networkx',
    'mgwr', 'mgwr.gwr', 'mgwr.sel_bw', 'libpysal',
    'sklearn', 'sklearn.svm', 'sklearn.preprocessing',
    'PIL', 'yaml', 'jinja2',
    'python_multipart', 'multipart',
    'aiofiles', 'importlib', 'importlib.metadata',
    'webview', 'webview.platforms', 'webview.platforms.winforms',
    'PySide6', 'PySide6.QtWidgets', 'PySide6.QtCore', 'PySide6.QtGui',
    'matplotlib.backends.backend_qtagg', 'matplotlib.backends.backend_qt',
    'clr', 'pythonnet',
]

# Exclude heavy packages not needed at runtime
excludes = [
    'tkinter', 'IPython', 'jupyter', 'notebook',
    'pytest', 'setuptools', 'pip', 'wheel',
    'sphinx', 'docutils',
    'torch', 'torchvision', 'torchaudio', 'tensorflow', 'tensorboard',
    'sympy', 'mpmath',
    'dask', 'distributed',
    'numba', 'llvmlite',
    'sqlalchemy', 'alembic',
    'flask', 'django',
    'bokeh', 'plotly', 'dash',
    'xarray', 'netCDF4', 'h5py',
    'GDAL', 'osgeo',
    # Exclude unused Qt modules (PySide6)
    'PySide6.QtWebEngine', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
    'PySide6.QtWebChannel', 'PySide6.QtWebSockets',
    'PySide6.QtQuick', 'PySide6.QtQml', 'PySide6.QtQuickWidgets',
    'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
    'PySide6.QtPrintSupport', 'PySide6.QtSql',
    'PySide6.QtTest', 'PySide6.QtSvg', 'PySide6.QtSvgWidgets',
    'PySide6.QtDesigner', 'PySide6.QtHelp',
    'PySide6.QtLocation', 'PySide6.QtPositioning',
    'PySide6.QtSensors', 'PySide6.QtSerialPort', 'PySide6.QtSerialBus',
    'PySide6.QtBluetooth', 'PySide6.QtNfc',
    'PySide6.QtXml', 'PySide6.QtXmlPatterns',
    'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets',
    'PySide6.QtCharts', 'PySide6.QtDataVisualization',
    'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.Qt3DInput', 'PySide6.Qt3DLogic',
    'PySide6.QtStateMachine', 'PySide6.QtConcurrent',
    'PySide6.QtDBus', 'PySide6.QtTextToSpeech',
]

a = Analysis(
    ['native_ui.py'],
    pathex=[str(_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# For a single-file exe with console (user can see logs)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='eco_toolbox',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,          # Show console for server logs
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
