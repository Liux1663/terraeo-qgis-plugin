# TerraEO Official QGIS 3.22+ Plugin (`terraeo_sr` v3.0.0)

[![Platform](https://img.shields.io/badge/Live_Platform-terraeo.com-0ea5e9)](https://terraeo.com)
[![Download ZIP](https://img.shields.io/badge/Download_Plugin-.zip-10b981)](https://terraeo.com/downloads/terraeo-qgis-plugin.zip)
[![QGIS](https://img.shields.io/badge/QGIS-3.22%2B-589632)](https://qgis.org)
[![License: GPL v2+](https://img.shields.io/badge/License-GPL_v2%2B-22c55e.svg)](LICENSE)

Official **zero-dependency QGIS 3.22+ desktop plugin** bringing three operational **[TerraEO](https://terraeo.com)** satellite & physical risk engines straight onto your QGIS map canvas (uses only Python stdlib `urllib` + `qgis.PyQt` + `qgis.core` — **zero `pip install` needed**):

1. **Tab 1 — EU EUDR Sentinel-1 SAR & EU TRACES NT GeoJSON Auto-Repair (Zero-Key Starter!)**
   - Grab any active polygon/point vector layer directly from QGIS (auto-reprojected to `EPSG:4326` WGS-84) or load a `.geojson` file.
   - Auto-repairs **EU TRACES NT** geometry rejections (open polygon rings, duplicate vertices, `<6` decimal precision warnings, self-intersections, `>=4 ha` polygon rule).
   - Queries live **Copernicus Sentinel-1 RTC C-Band SAR (cloud-penetrating radar)** + **ESA WorldCover 2020 (10m)** pixel statistics and loads the repaired TRACES layer + **SHA-256 provenance hash** directly onto the QGIS canvas.
2. **Tab 2 — 3D Terrain Wildfire Spread & Optimal Fuel-Break Containment (Zero-Key Starter!)**
   - Click **Use Map Center**, set wind speed/direction and fuel-break budget (`km`), and load the 72h unmitigated perimeter, mitigated perimeter, and GPS fuel-break corridor directly into QGIS (`-82%` burned exposure, `83.5%` Sorensen-Dice US NIFC benchmark).
3. **Tab 3 — 1.0m True Four-Band (`RGB + NIR`) Sentinel-2 Super-Resolution**
   - Reconstructs free 10m Sentinel-2 L2A imagery into calibrated 1.0m 4-Band GeoTIFFs (`r = 0.9926` NDVI correlation, `0.00m` spatial shift), SAM-3 change detection, and SAR cloud removal.

![TerraEO Live Earth Intelligence](assets/terraeo_demo.gif)

---

## 10-Second Installation in QGIS

1. Download **[`terraeo_sr_qgis_plugin.zip`](https://terraeo.com/downloads/terraeo-qgis-plugin.zip)** (or from [`dist/terraeo_sr_qgis_plugin.zip`](dist/terraeo_sr_qgis_plugin.zip) in this repository).
2. Open **QGIS 3.22+** → **Plugins** → **Manage and Install Plugins...** → **Install from ZIP**.
3. Select `terraeo_sr_qgis_plugin.zip` and click **Install Plugin**.
4. Click the **TerraEO** toolbar icon (or **Vector → TerraEO**) to launch the 3-tab workbench!

---

## Browser Workbenches & Wholesale API (`$0.20/plot`)

- **EU EUDR Sentinel-1 Radar Desk**: [https://terraeo.com/eudr](https://terraeo.com/eudr)
- **3D Wildfire Containment Desk**: [https://terraeo.com/fire](https://terraeo.com/fire)
- **Live Offshore MetOcean Desk**: [https://terraeo.com/energy](https://terraeo.com/energy)
- **Free Sandbox API Key & Plans (`$49–$499/mo`)**: [https://terraeo.com/workspace](https://terraeo.com/workspace)
- **MCP Server for Claude / Cursor**: [https://github.com/Liux1663/terraeo-mcp](https://github.com/Liux1663/terraeo-mcp)
- **Python SDK & CLI**: [https://github.com/Liux1663/terraeo-python-sdk](https://github.com/Liux1663/terraeo-python-sdk)

## License

GNU General Public License v2.0 or later (required for all official QGIS plugins) © [TerraEO](https://terraeo.com) (`support@terraeo.com`)
