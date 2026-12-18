# -*- coding: utf-8 -*-
"""
TerraEO Suite — EU EUDR Sentinel-1 SAR Audit, 3D Wildfire Fuel-Break & 1.0m Sentinel-2 SR Plugin for QGIS 3.x.
Zero external Python dependencies (uses stdlib urllib + qgis.PyQt + qgis.core).
"""
from __future__ import annotations

import http.client
import json
import os
import pathlib
import tempfile
import urllib.parse

from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtGui import QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsGeometry,
    QgsMapLayerType,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
)

PREF_AUTH_SLOT = "terraeo/client_code"
SETTINGS_BASE_URL = "terraeo/base_url"
DEFAULT_BASE_URL = "https://terraeo.com"


def _raw_http_request(
    url: str,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict | None = None,
    timeout: int = 45,
    max_redirects: int = 3,
) -> tuple[int, bytes]:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        raise ValueError("Only http and https endpoints are permitted.")
    conn_cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    target = parsed.path or "/"
    if parsed.query:
        target = f"{target}?{parsed.query}"
    conn = conn_cls(parsed.hostname, port, timeout=timeout)
    try:
        conn.request(method, target, body=body, headers=headers or {})
        resp = conn.getresponse()
        status = resp.status
        location = resp.getheader("Location")
        payload = resp.read()
    finally:
        conn.close()
    if status in (301, 302, 303, 307, 308) and location and max_redirects > 0:
        next_url = urllib.parse.urljoin(url, location)
        next_method = "GET" if status == 303 else method
        next_body = None if status == 303 else body
        return _raw_http_request(next_url, next_method, next_body, headers, timeout, max_redirects - 1)
    return status, payload


def _http_json(url: str, method: str = "GET", payload: dict | None = None, access_code: str = "", timeout: int = 45) -> dict:
    headers = {"Accept": "application/json", "User-Agent": "TerraEO-QGIS-Plugin/3.0.1"}
    if access_code:
        headers["Authorization"] = f"Bearer {access_code.strip()}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    try:
        status, raw = _raw_http_request(url, method=method, body=data, headers=headers, timeout=timeout)
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc
    text = raw.decode("utf-8", errors="replace")
    if status >= 400:
        try:
            detail = json.loads(text).get("detail", text)
        except Exception:
            detail = text
        raise RuntimeError(f"HTTP {status}: {detail}")
    return json.loads(text)


def _download_file(url: str, dest_path: str, timeout: int = 120) -> str:
    status, raw = _raw_http_request(
        url,
        method="GET",
        headers={"User-Agent": "TerraEO-QGIS-Plugin/3.0.1"},
        timeout=timeout,
    )
    if status >= 400:
        raise RuntimeError(f"Download failed with HTTP {status}")
    pathlib.Path(dest_path).write_bytes(raw)
    return dest_path


class TerraEODialog(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent or iface.mainWindow())
        self.iface = iface
        self.settings = QSettings()
        self.setWindowTitle("TerraEO — EU EUDR Radar Audit · 3D Wildfire · 1.0m Sentinel-2 SR")
        self.setMinimumWidth(590)
        self._build_ui()

    @staticmethod
    def _spin(lo: float, hi: float, val: float, decimals: int = 5, step: float = 0.005) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setDecimals(decimals)
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setValue(val)
        return s

    def _build_ui(self):
        root = QVBoxLayout(self)

        header = QLabel(
            "<b>TerraEO Earth Observation &amp; Compliance Suite v3.0</b><br/>"
            "<span style='color:#64748b;'>Zero-key EUDR &amp; Wildfire starter checks · Free API key &amp; wholesale plans ($0.20/plot) at "
            "<a href='https://terraeo.com/workspace'>terraeo.com/workspace</a></span>"
        )
        header.setOpenExternalLinks(True)
        root.addWidget(header)

        # Shared Connection Bar
        conn = QFormLayout()
        self.base_url_edit = QLineEdit(self.settings.value(SETTINGS_BASE_URL, DEFAULT_BASE_URL))
        conn.addRow("API Endpoint:", self.base_url_edit)

        key_row = QHBoxLayout()
        self.auth_edit = QLineEdit(self.settings.value(PREF_AUTH_SLOT, ""))
        self.auth_edit.setPlaceholderText("Optional for EUDR/Wildfire · Required for 1.0m SR (teo_live_...)")
        self.auth_edit.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.check_btn = QPushButton("Check Quota")
        self.check_btn.clicked.connect(self._on_check_quota)
        key_row.addWidget(self.auth_edit, 1)
        key_row.addWidget(self.check_btn)
        conn.addRow("Access Key:", key_row)
        root.addLayout(conn)

        # 3 Operational Tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_eudr_tab(), "1. EU EUDR Radar & TRACES Repair")
        self.tabs.addTab(self._build_fire_tab(), "2. 3D Wildfire Fuel-Break")
        self.tabs.addTab(self._build_sr_tab(), "3. 1.0m Sentinel-2 SR")
        root.addWidget(self.tabs)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(165)
        self.log_box.setPlaceholderText("Live Copernicus Sentinel-1/2 telemetry, EU TRACES repairs & SHA-256 receipts appear here...")
        root.addWidget(self.log_box)

    def _build_eudr_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()

        src_row = QHBoxLayout()
        btn_layer = QPushButton("Grab Active QGIS Vector Layer")
        btn_layer.clicked.connect(self._on_grab_active_vector)
        btn_file = QPushButton("Load .geojson File...")
        btn_file.clicked.connect(self._on_load_geojson_file)
        src_row.addWidget(btn_layer)
        src_row.addWidget(btn_file)
        form.addRow("Input Geometry:", src_row)

        self.eudr_comm = QComboBox()
        for label, code in [
            ("Wood & Furniture (Timber)", "wood"),
            ("Natural Rubber & Tires", "rubber"),
            ("Coffee", "coffee"),
            ("Cocoa", "cocoa"),
            ("Oil Palm", "palm_oil"),
            ("Soy", "soy"),
            ("Cattle", "cattle"),
        ]:
            self.eudr_comm.addItem(label, code)
        form.addRow("EUDR Commodity:", self.eudr_comm)

        meta_row = QHBoxLayout()
        self.eudr_country = QLineEdit("IDN")
        self.eudr_country.setMaximumWidth(80)
        self.eudr_ref = QLineEdit("QGIS-PARCEL-2026-01")
        meta_row.addWidget(QLabel("ISO-3:"))
        meta_row.addWidget(self.eudr_country)
        meta_row.addWidget(QLabel("Plot Ref:"))
        meta_row.addWidget(self.eudr_ref, 1)
        form.addRow("Origin & Lot ID:", meta_row)

        self.eudr_geojson_edit = QTextEdit()
        self.eudr_geojson_edit.setMaximumHeight(95)
        self.eudr_geojson_edit.setPlainText(
            '{"type":"Polygon","coordinates":[[[101.42041,-0.51192],[101.42815,-0.51145],[101.42886,-0.51798],[101.42412,-0.51914],[101.41998,-0.51621]]]}'
        )
        form.addRow("GeoJSON (WGS-84):", self.eudr_geojson_edit)
        lay.addLayout(form)

        self.eudr_btn = QPushButton("Verify EUDR (Sentinel-1 SAR + ESA 2020) & Load Repaired TRACES Layer")
        self.eudr_btn.setStyleSheet(
            "QPushButton { background-color:#059669; color:white; font-weight:600; padding:9px; border-radius:5px; }"
            "QPushButton:hover { background-color:#10b981; }"
        )
        self.eudr_btn.clicked.connect(self._on_run_eudr)
        lay.addWidget(self.eudr_btn)
        return w

    def _build_fire_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()

        pt_row = QHBoxLayout()
        self.fire_lat = self._spin(-85.0, 85.0, 35.1280, 4, 0.01)
        self.fire_lon = self._spin(-180.0, 180.0, -119.4420, 4, 0.01)
        btn_center = QPushButton("Use Map Center")
        btn_center.clicked.connect(self._on_use_canvas_center)
        pt_row.addWidget(QLabel("Lat:"))
        pt_row.addWidget(self.fire_lat)
        pt_row.addWidget(QLabel("Lon:"))
        pt_row.addWidget(self.fire_lon)
        pt_row.addWidget(btn_center)
        form.addRow("Asset Location:", pt_row)

        wx_row = QHBoxLayout()
        self.fire_wind = self._spin(1.0, 45.0, 13.5, 1, 0.5)
        self.fire_dir = self._spin(0.0, 360.0, 235.0, 0, 5.0)
        self.fire_budget = self._spin(0.5, 25.0, 3.0, 1, 0.5)
        wx_row.addWidget(QLabel("Wind (m/s):"))
        wx_row.addWidget(self.fire_wind)
        wx_row.addWidget(QLabel("Dir (°):"))
        wx_row.addWidget(self.fire_dir)
        wx_row.addWidget(QLabel("Break (km):"))
        wx_row.addWidget(self.fire_budget)
        form.addRow("Weather & Budget:", wx_row)
        lay.addLayout(form)

        self.fire_btn = QPushButton("Compute 72h Wildfire Perimeters & Optimal Fuel-Break Layer")
        self.fire_btn.setStyleSheet(
            "QPushButton { background-color:#d97706; color:white; font-weight:600; padding:9px; border-radius:5px; }"
            "QPushButton:hover { background-color:#f59e0b; }"
        )
        self.fire_btn.clicked.connect(self._on_run_fire)
        lay.addWidget(self.fire_btn)
        return w

    def _build_sr_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        form = QFormLayout()

        self.task_combo = QComboBox()
        self.task_combo.addItem("1.0m True 4-Band Super-Resolution (RGB + NIR)", "sr_1m_4band")
        self.task_combo.addItem("SAM-3 Structural Change Detection", "sam3_change")
        self.task_combo.addItem("SAR-Guided Optical Cloud Removal", "cloud_removal")
        form.addRow("Processing Task:", self.task_combo)

        self.priors_chk = QCheckBox("Enable Sentinel-1 SAR + OpenStreetMap structure-tensor priors")
        self.priors_chk.setChecked(True)
        form.addRow("Physics Priors:", self.priors_chk)

        bbox_row = QHBoxLayout()
        self.min_lon = self._spin(-180.0, 180.0, 117.1850)
        self.min_lat = self._spin(-85.0, 85.0, 36.6450)
        self.max_lon = self._spin(-180.0, 180.0, 117.1970)
        self.max_lat = self._spin(-85.0, 85.0, 36.6550)
        for lbl, sp in (("W:", self.min_lon), ("S:", self.min_lat), ("E:", self.max_lon), ("N:", self.max_lat)):
            bbox_row.addWidget(QLabel(lbl))
            bbox_row.addWidget(sp)
        form.addRow("AOI BBox (WGS-84):", bbox_row)

        canvas_btn = QPushButton("Use Current QGIS Map Canvas Extent")
        canvas_btn.clicked.connect(self._on_use_canvas_extent)
        form.addRow("", canvas_btn)

        out_row = QHBoxLayout()
        default_out = str(pathlib.Path(tempfile.gettempdir()) / "terraeo_1m_4band.tif")
        self.out_path_edit = QLineEdit(default_out)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._on_browse_out)
        out_row.addWidget(self.out_path_edit, 1)
        out_row.addWidget(browse_btn)
        form.addRow("Save GeoTIFF As:", out_row)
        lay.addLayout(form)

        self.run_btn = QPushButton("Run 1.0m Super-Resolution & Load GeoTIFF in QGIS")
        self.run_btn.setStyleSheet(
            "QPushButton { background-color:#0891b2; color:white; font-weight:600; padding:9px; border-radius:5px; }"
            "QPushButton:hover { background-color:#06b6d4; }"
        )
        self.run_btn.clicked.connect(self._on_run_sr)
        lay.addWidget(self.run_btn)
        return w

    def _log(self, msg: str):
        self.log_box.append(msg)

    def _save_settings(self):
        self.settings.setValue(SETTINGS_BASE_URL, self.base_url_edit.text().strip().rstrip("/"))
        self.settings.setValue(PREF_AUTH_SLOT, self.auth_edit.text().strip())

    def _on_grab_active_vector(self):
        layer = self.iface.activeLayer()
        if not layer or layer.type() != QgsMapLayerType.VectorLayer:
            QMessageBox.warning(self, "TerraEO", "Select a polygon or point Vector Layer in the QGIS Layers panel first.")
            return
        feats = list(layer.selectedFeatures()) or list(layer.getFeatures())
        if not feats:
            QMessageBox.warning(self, "TerraEO", "Selected vector layer contains no features.")
            return
        geom = QgsGeometry(feats[0].geometry())
        src_crs = layer.crs()
        dst_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        if src_crs.isValid() and src_crs != dst_crs:
            geom.transform(QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance()))
        self.eudr_geojson_edit.setPlainText(geom.asJson())
        self._log(f"Extracted WGS-84 geometry from active layer '{layer.name()}'.")

    def _on_load_geojson_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open Supplier GeoJSON", "", "GeoJSON (*.geojson *.json)")
        if path:
            self.eudr_geojson_edit.setPlainText(pathlib.Path(path).read_text(encoding="utf-8"))
            self._log(f"Loaded GeoJSON from {path}")

    def _on_use_canvas_center(self):
        canvas = self.iface.mapCanvas()
        pt = canvas.extent().center()
        src_crs = canvas.mapSettings().destinationCrs()
        dst_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        if src_crs.isValid() and src_crs != dst_crs:
            pt = QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance()).transform(pt)
        self.fire_lat.setValue(pt.y())
        self.fire_lon.setValue(pt.x())
        self._log(f"Captured map center (WGS-84): lat={pt.y():.4f}, lon={pt.x():.4f}")

    def _on_browse_out(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save 1.0m GeoTIFF", self.out_path_edit.text(), "GeoTIFF (*.tif)")
        if path:
            self.out_path_edit.setText(path)

    def _on_use_canvas_extent(self):
        canvas = self.iface.mapCanvas()
        extent = canvas.extent()
        src_crs = canvas.mapSettings().destinationCrs()
        dst_crs = QgsCoordinateReferenceSystem("EPSG:4326")
        if src_crs.isValid() and src_crs != dst_crs:
            xform = QgsCoordinateTransform(src_crs, dst_crs, QgsProject.instance())
            extent = xform.transformBoundingBox(extent)
        self.min_lon.setValue(extent.xMinimum())
        self.min_lat.setValue(extent.yMinimum())
        self.max_lon.setValue(extent.xMaximum())
        self.max_lat.setValue(extent.yMaximum())
        self._log(
            f"Captured canvas extent (WGS-84): [{extent.xMinimum():.5f}, {extent.yMinimum():.5f}, "
            f"{extent.xMaximum():.5f}, {extent.yMaximum():.5f}]"
        )

    def _on_check_quota(self):
        self._save_settings()
        base = self.base_url_edit.text().strip().rstrip("/")
        code_val = self.auth_edit.text().strip()
        if not code_val:
            QMessageBox.information(
                self,
                "TerraEO Free Starter",
                "EUDR and Wildfire checks run immediately without a key.\n"
                "Mint a free sandbox key for batch usage & 1.0m SR at https://terraeo.com/workspace",
            )
            return
        try:
            info = _http_json(f"{base}/v1/account/usage", method="GET", access_code=code_val)
            self._log(
                f"Account: {info['email']} | Tier: {info['tier']} | "
                f"EUDR: {info.get('eudr_remaining', '—')} | Fire: {info.get('fire_remaining', '—')} | "
                f"1.0m SR: {info.get('remaining_km2', '—')} km²"
            )
        except Exception as exc:
            QMessageBox.critical(self, "TerraEO API Error", str(exc))

    def _on_run_eudr(self):
        self._save_settings()
        base = self.base_url_edit.text().strip().rstrip("/")
        code_val = self.auth_edit.text().strip()
        try:
            raw_gj = json.loads(self.eudr_geojson_edit.toPlainText().strip())
        except Exception as exc:
            QMessageBox.warning(self, "Invalid GeoJSON", f"Could not parse GeoJSON: {exc}")
            return

        self.eudr_btn.setEnabled(False)
        self._log("Querying live Copernicus Sentinel-1 RTC SAR + ESA WorldCover 2020 (10m)...")
        try:
            res = _http_json(
                f"{base}/v1/eudr/verify",
                method="POST",
                access_code=code_val,
                payload={
                    "geojson": raw_gj,
                    "commodity": self.eudr_comm.currentData(),
                    "country_iso": self.eudr_country.text().strip().upper() or "IDN",
                    "plot_ref": self.eudr_ref.text().strip() or "QGIS-PLOT",
                },
            )
            ga = res.get("geometry_audit") or {}
            pt = res.get("physical_telemetry") or {}
            ass = res.get("assessment") or {}
            prov = res.get("provenance") or {}
            self._log(
                f"[{res.get('check_id')}] Verdict: {ass.get('verdict')} (Risk {ass.get('deforestation_risk_score')}/100) | "
                f"Area: {ga.get('area_ha')} ha | TRACES Valid: {ass.get('traces_nt_ready')}"
            )
            self._log(
                f"ESA 2020 Forest: {pt.get('jrc_2020_forest_overlap_pct')}% | "
                f"Sentinel-1 VH Delta: {pt.get('sentinel1_sar_vh_delta_db')} dB | "
                f"SHA-256: {str(prov.get('sha256', ''))[:24]}..."
            )
            for rep in ga.get("repairs_applied") or []:
                self._log(f"  ✓ Auto-Repair: {rep}")

            fc = {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {
                            "check_id": res.get("check_id"),
                            "plot_ref": res.get("plot_ref"),
                            "commodity": res.get("commodity"),
                            "country_iso": res.get("country_iso"),
                            "area_ha": ga.get("area_ha"),
                            "verdict": ass.get("verdict"),
                            "risk_score": ass.get("deforestation_risk_score"),
                            "forest_2020_pct": pt.get("jrc_2020_forest_overlap_pct"),
                            "s1_vh_delta_db": pt.get("sentinel1_sar_vh_delta_db"),
                            "sha256": prov.get("sha256"),
                        },
                        "geometry": ga.get("repaired_geometry"),
                    }
                ],
            }
            out_gj = pathlib.Path(tempfile.gettempdir()) / f"terraeo_traces_{res.get('check_id', 'plot')}.geojson"
            out_gj.write_text(json.dumps(fc, indent=2), encoding="utf-8")
            vlayer = QgsVectorLayer(str(out_gj), f"EUDR_{ass.get('risk_tier', 'AUDIT')}_{res.get('plot_ref', 'Plot')}", "ogr")
            if vlayer.isValid():
                QgsProject.instance().addMapLayer(vlayer)
                self.iface.mapCanvas().setExtent(vlayer.extent())
                self.iface.mapCanvas().refresh()
                self._log(f"Loaded repaired EU TRACES layer -> {out_gj}")
        except Exception as exc:
            self._log(f"ERROR: {exc}")
            QMessageBox.critical(self, "TerraEO EUDR Check Failed", str(exc))
        finally:
            self.eudr_btn.setEnabled(True)

    def _on_run_fire(self):
        self._save_settings()
        base = self.base_url_edit.text().strip().rstrip("/")
        code_val = self.auth_edit.text().strip()
        self.fire_btn.setEnabled(False)
        self._log("Computing 72h slope-wind wildfire spread & optimal fuel-break corridor...")
        try:
            res = _http_json(
                f"{base}/v1/fire/optimize",
                method="POST",
                access_code=code_val,
                payload={
                    "lat": self.fire_lat.value(),
                    "lon": self.fire_lon.value(),
                    "asset_type": "utility_solar",
                    "wind_speed_ms": self.fire_wind.value(),
                    "wind_dir_deg": self.fire_dir.value(),
                    "firebreak_budget_km": self.fire_budget.value(),
                },
            )
            ps = res.get("physics_summary") or {}
            self._log(
                f"Burned Area Reduction: -{ps.get('burned_area_reduction_pct')}% "
                f"({ps.get('unmitigated_burned_ha')} ha -> {ps.get('mitigated_burned_ha')} ha) | "
                f"Est. Insurance Credit: {ps.get('est_underwriting_credit_pct')}%"
            )
            layers_gj = res.get("geojson_layers") or res.get("geojson")
            if layers_gj:
                out_gj = pathlib.Path(tempfile.gettempdir()) / "terraeo_wildfire_containment.geojson"
                out_gj.write_text(json.dumps(layers_gj, indent=2), encoding="utf-8")
                vlayer = QgsVectorLayer(str(out_gj), f"TerraEO_FireBreak_{self.fire_lat.value():.2f}_{self.fire_lon.value():.2f}", "ogr")
                if vlayer.isValid():
                    QgsProject.instance().addMapLayer(vlayer)
                    self.iface.mapCanvas().setExtent(vlayer.extent())
                    self.iface.mapCanvas().refresh()
                    self._log(f"Loaded wildfire & fuel-break layer into QGIS -> {out_gj}")
        except Exception as exc:
            self._log(f"ERROR: {exc}")
            QMessageBox.critical(self, "TerraEO Wildfire Failed", str(exc))
        finally:
            self.fire_btn.setEnabled(True)

    def _on_run_sr(self):
        self._save_settings()
        base = self.base_url_edit.text().strip().rstrip("/")
        code_val = self.auth_edit.text().strip()
        if not code_val:
            QMessageBox.warning(
                self,
                "TerraEO",
                "1.0m Super-Resolution requires an access key. Mint a free 10 km² sandbox key at https://terraeo.com/workspace",
            )
            return

        bbox = [self.min_lon.value(), self.min_lat.value(), self.max_lon.value(), self.max_lat.value()]
        task = self.task_combo.currentData()
        out_path = self.out_path_edit.text().strip() or str(pathlib.Path(tempfile.gettempdir()) / "terraeo_1m_4band.tif")

        self.run_btn.setEnabled(False)
        self._log(f"Submitting {task} job for bbox={bbox} ...")
        try:
            job = _http_json(
                f"{base}/v1/sr/jobs",
                method="POST",
                access_code=code_val,
                payload={"bbox": bbox, "task": task, "include_sar_osm_priors": self.priors_chk.isChecked()},
            )
            self._log(f"Job {job['job_id']} | status={job['status']} | area={job['area_km2']} km²")
            result = job.get("result", {})
            geotiff_url = result.get("geotiff_url")
            if geotiff_url:
                if geotiff_url.startswith("/"):
                    geotiff_url = base + geotiff_url
                _download_file(geotiff_url, out_path)
                layer_name = f"TerraEO_1m_{job['job_id'][-6:]}"
                rlayer = QgsRasterLayer(out_path, layer_name)
                if rlayer.isValid():
                    QgsProject.instance().addMapLayer(rlayer)
                    self.iface.mapCanvas().setExtent(rlayer.extent())
                    self.iface.mapCanvas().refresh()
                    self._log(f"Loaded 1.0m 4-Band GeoTIFF layer '{layer_name}'.")
        except Exception as exc:
            self._log(f"ERROR: {exc}")
            QMessageBox.critical(self, "TerraEO Job Failed", str(exc))
        finally:
            self.run_btn.setEnabled(True)


class TerraEOPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.plugin_dir = os.path.dirname(__file__)

    def initGui(self):
        icon_path = os.path.join(self.plugin_dir, "icon.png")
        self.action = QAction(QIcon(icon_path), "TerraEO — EUDR Radar, 3D Wildfire & 1.0m SR", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu("&TerraEO", self.action)

    def unload(self):
        if self.action:
            self.iface.removePluginVectorMenu("&TerraEO", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None

    def run(self):
        dlg = TerraEODialog(self.iface)
        dlg.exec()
