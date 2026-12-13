# -*- coding: utf-8 -*-
"""beeDip - main plugin class."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QCursor
from qgis.PyQt.QtWidgets import QAction, QMessageBox
from qgis.core import (
    QgsCoordinateTransform, QgsFeature, QgsFeatureRequest, QgsGeometry,
    QgsPointXY, QgsProject, QgsRectangle, QgsSettings, Qgis,
)

from .core import (
    KIND_ATTITUDE, KIND_FAULT, PROP_KIND, beedip_layers, copy_photos, find_layer,
    fill_latlon, get_or_create_layer, icon, refresh_symbols, next_id, nearest_toponym, project_dir,
)
from .dialogs import DELETE_CODE, AttitudeDialog, InfoDialog, TableDialog
from .tools import ClickTool, LassoTool

TITLE = "beeDip"
PICK_PIXELS = 8


class BeeDip:
    def __init__(self, iface):
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.actions = []
        self.toolbar = None

    # ------------------------------------------------------------------ GUI
    def initGui(self):
        win = self.iface.mainWindow()
        self.toolbar = self.iface.addToolBar("beeDip")
        self.toolbar.setObjectName("beeDipToolbar")

        self.act_att = QAction(icon("bed_attitude"), "bed_attitude: create the layer / add bedding attitudes", win)
        self.act_fault = QAction(icon("fault_data"), "fault_data: create the layer / add fault data", win)
        self.act_info = QAction(icon("info"), "Data sheet of a point (click on the point)", win)
        self.act_table = QAction(icon("lasso"),
                                 "Table: select with the lasso (right click = all points)", win)
        self.act_erase = QAction(icon("eraser"), "Eraser: delete a point (click on the point)", win)
        for a in (self.act_att, self.act_fault, self.act_info, self.act_table, self.act_erase):
            a.setCheckable(True)
            self.toolbar.addAction(a)
            self.iface.addPluginToMenu("&beeDip", a)
            self.actions.append(a)

        self.tool_att = ClickTool(self.canvas, lambda p, m: self.on_point_click(KIND_ATTITUDE, p, m))
        self.tool_fault = ClickTool(self.canvas, lambda p, m: self.on_point_click(KIND_FAULT, p, m))
        self.tool_info = ClickTool(self.canvas, self.on_info_click)
        self.tool_table = LassoTool(self.canvas, self.on_lasso)
        self.tool_erase = ClickTool(self.canvas, self.on_erase)
        self.tool_erase.setCursor(QCursor(icon("eraser").pixmap(32, 32), 4, 26))
        for tool, act in ((self.tool_att, self.act_att), (self.tool_fault, self.act_fault),
                          (self.tool_info, self.act_info), (self.tool_table, self.act_table),
                          (self.tool_erase, self.act_erase)):
            tool.setAction(act)

        self.act_att.triggered.connect(lambda: self.activate_layer_tool(KIND_ATTITUDE))
        self.act_fault.triggered.connect(lambda: self.activate_layer_tool(KIND_FAULT))
        self.act_info.triggered.connect(lambda: self._activate(self.tool_info, self.act_info))
        self.act_table.triggered.connect(lambda: self._activate(self.tool_table, self.act_table))
        self.act_erase.triggered.connect(lambda: self._activate(self.tool_erase, self.act_erase))

    def unload(self):
        for t in (self.tool_att, self.tool_fault, self.tool_info, self.tool_table, self.tool_erase):
            if self.canvas.mapTool() is t:
                self.canvas.unsetMapTool(t)
        for a in self.actions:
            self.iface.removePluginMenu("&beeDip", a)
        if self.toolbar:
            del self.toolbar
        self.actions = []

    # --------------------------------------------------------------- utilità
    def msg(self, text, level=Qgis.Info, secs=5):
        self.iface.messageBar().pushMessage(TITLE, text, level=level, duration=secs)

    def _need_project(self, act):
        if project_dir():
            return True
        QMessageBox.warning(self.iface.mainWindow(), TITLE,
                            "Save the project (.qgz) first: beeDip layers are created "
                            "in the folder that contains the project file.")
        act.setChecked(False)
        return False

    def _activate(self, tool, act):
        if not self._need_project(act):
            return
        if not beedip_layers():
            self.msg("There is no beeDip layer yet: use the bed_attitude or fault_data button first.", Qgis.Warning)
            act.setChecked(False)
            return
        self.canvas.setMapTool(tool)
        if tool is self.tool_table:
            self.msg("Draw the lasso holding the left button; right click = all points.")

    def _to_layer(self, layer, point):
        tr = QgsCoordinateTransform(self.canvas.mapSettings().destinationCrs(), layer.crs(),
                                    QgsProject.instance())
        return tr.transform(point)

    def _nearest_feature(self, layer, map_point):
        """Layer point nearest to the click, within PICK_PIXELS pixels (or None)."""
        tol = self.canvas.mapUnitsPerPixel() * PICK_PIXELS
        rect = QgsRectangle(map_point.x() - tol, map_point.y() - tol, map_point.x() + tol, map_point.y() + tol)
        tr = QgsCoordinateTransform(self.canvas.mapSettings().destinationCrs(), layer.crs(), QgsProject.instance())
        rect_l = tr.transformBoundingBox(rect)
        click = QgsGeometry.fromPointXY(self._to_layer(layer, map_point))
        best, bd = None, None
        for f in layer.getFeatures(QgsFeatureRequest().setFilterRect(rect_l)):
            d = f.geometry().distance(click)
            if bd is None or d < bd:
                best, bd = f, d
        return best, bd

    # ------------------------------------------------- giaciture / faglie
    def activate_layer_tool(self, kind):
        act, tool = ((self.act_att, self.tool_att) if kind == KIND_ATTITUDE
                     else (self.act_fault, self.tool_fault))
        if not self._need_project(act):
            return
        try:
            layer, created = get_or_create_layer(kind)
        except Exception as e:  # noqa
            QMessageBox.critical(self.iface.mainWindow(), TITLE, str(e))
            act.setChecked(False)
            return
        if not created:
            refresh_symbols(layer)
        self.iface.setActiveLayer(layer)
        if created:
            self.msg("Layer «{}» created in the project folder. "
                     "Click on the map to add a measurement.".format(kind), Qgis.Success)
        else:
            self.msg("Click on the map to add a measurement (click on an existing point = edit; "
                     "Shift+click = new point close to another one).")
        self.canvas.setMapTool(tool)

    def on_point_click(self, kind, map_point, modifiers):
        layer = find_layer(kind)
        if layer is None:
            return
        settings = QgsSettings()
        surveyor = settings.value("beeDip/surveyor", "")
        parent = self.iface.mainWindow()

        existing = None
        if not (modifiers & Qt.ShiftModifier):
            existing, _d = self._nearest_feature(layer, map_point)

        if existing is not None:
            dlg = AttitudeDialog(parent, feature=existing, kind=kind)
            res = dlg.exec_()
            if res == DELETE_CODE:
                self._delete(layer, existing.id())
            elif res:
                self._save(layer, dlg.values(), feature=existing)
            return

        loc = nearest_toponym(map_point, self.canvas.mapSettings().destinationCrs())
        dlg = AttitudeDialog(parent, locality=loc, surveyor=surveyor, kind=kind)
        if dlg.exec_():
            vals = dlg.values()
            settings.setValue("beeDip/surveyor", vals["surveyor"])
            self._save(layer, vals, point=self._to_layer(layer, map_point))

    def _apply(self, feat, vals, kind):
        new = [p for p, is_new in vals["photos"] if is_new]
        copied = iter(copy_photos(new, kind)) if new else iter(())
        photos = [next(copied) if is_new else p for p, is_new in vals["photos"]]
        for k, v in vals.items():
            if k != "photos" and feat.fields().indexOf(k) >= 0:
                feat[k] = v
        feat["photo"] = ";".join(photos)

    def _save(self, layer, vals, point=None, feature=None):
        try:
            if feature is None:
                feat = QgsFeature(layer.fields())
                feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(point)))
                feat["id"] = next_id(layer)
                self._apply(feat, vals, layer.customProperty(PROP_KIND))
                fill_latlon(layer, feat)
                ok = layer.addFeature(feat) if layer.isEditable() else layer.dataProvider().addFeatures([feat])[0]
            else:
                feat = QgsFeature(feature)
                self._apply(feat, vals, layer.customProperty(PROP_KIND))
                fill_latlon(layer, feat)
                if layer.isEditable():
                    ok = layer.updateFeature(feat)
                else:
                    attrs = {i: feat.attribute(i) for i in range(layer.fields().count())
                             if layer.fields().at(i).name() != "fid"}
                    ok = layer.dataProvider().changeAttributeValues({feat.id(): attrs})
        except Exception as e:  # noqa
            QMessageBox.critical(self.iface.mainWindow(), TITLE, "Error while saving:\n{}".format(e))
            return
        if not ok:
            self.msg("Save failed.", Qgis.Critical)
            return
        layer.updateExtents()
        layer.triggerRepaint()
        self.msg("Measurement saved.", Qgis.Success, 2)

    def _delete(self, layer, fid):
        ok = layer.deleteFeature(fid) if layer.isEditable() else layer.dataProvider().deleteFeatures([fid])
        layer.triggerRepaint()
        self.msg("Point deleted." if ok else "Deletion failed.",
                 Qgis.Info if ok else Qgis.Critical, 3)

    # ---------------------------------------------------------- scheda dati
    def on_info_click(self, map_point, _modifiers):
        best, bd, blayer = None, None, None
        for layer in beedip_layers():
            f, d = self._nearest_feature(layer, map_point)
            if f is not None and (bd is None or d < bd):
                best, bd, blayer = f, d, layer
        if best is None:
            self.msg("No beeDip point at this position.", Qgis.Warning, 3)
            return
        InfoDialog(self.iface.mainWindow(), blayer, best).exec_()

    # ----------------------------------------------------------------- gomma
    def on_erase(self, map_point, _modifiers):
        best, bd, blayer = None, None, None
        for layer in beedip_layers():
            f, d = self._nearest_feature(layer, map_point)
            if f is not None and (bd is None or d < bd):
                best, bd, blayer = f, d, layer
        if best is None:
            self.msg("No beeDip point at this position.", Qgis.Warning, 3)
            return
        q = QMessageBox.question(self.iface.mainWindow(), TITLE,
                                 "Delete point no. {} of layer {}?".format(best["id"], blayer.name()))
        if q == QMessageBox.Yes:
            self._delete(blayer, best.id())

    # --------------------------------------------------------------- tabella
    def on_lasso(self, poly):
        groups = []
        for layer in beedip_layers():
            if poly is None:
                feats = list(layer.getFeatures())
            else:
                tr = QgsCoordinateTransform(self.canvas.mapSettings().destinationCrs(), layer.crs(),
                                            QgsProject.instance())
                pg = QgsGeometry(poly)
                pg.transform(tr)
                feats = [f for f in layer.getFeatures(QgsFeatureRequest().setFilterRect(pg.boundingBox()))
                         if pg.intersects(f.geometry())]
            if feats:
                layer.selectByIds([f.id() for f in feats])
                groups.append((layer, feats))
        if not groups:
            self.msg("No point selected.", Qgis.Warning, 3)
            return
        TableDialog(self.iface.mainWindow(), groups).exec_()
