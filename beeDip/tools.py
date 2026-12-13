# -*- coding: utf-8 -*-
"""beeDip - map tools."""
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.gui import QgsMapTool, QgsRubberBand
from qgis.core import QgsGeometry, QgsPointXY, QgsWkbTypes


class ClickTool(QgsMapTool):
    """Left click on the map -> callback(point_in_map_crs, modifiers)."""

    def __init__(self, canvas, callback):
        super().__init__(canvas)
        self.cb = callback
        self.setCursor(Qt.CrossCursor)

    def canvasReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.cb(self.toMapCoordinates(e.pos()), e.modifiers())


class LassoTool(QgsMapTool):
    """Freehand lasso. Release -> callback(polygon). Right click -> callback(None) = all points."""

    def __init__(self, canvas, callback):
        super().__init__(canvas)
        self.cb = callback
        self.points = []
        self.drawing = False
        self.rb = QgsRubberBand(canvas, QgsWkbTypes.PolygonGeometry)
        self.rb.setStrokeColor(QColor(0, 80, 255))
        self.rb.setFillColor(QColor(0, 80, 255, 50))
        self.rb.setWidth(2)
        self.setCursor(Qt.CrossCursor)

    def _clear(self):
        self.points = []
        self.drawing = False
        self.rb.reset(QgsWkbTypes.PolygonGeometry)

    def canvasPressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._clear()
            self.drawing = True
            p = self.toMapCoordinates(e.pos())
            self.points.append(QgsPointXY(p))
            self.rb.addPoint(p, True)

    def canvasMoveEvent(self, e):
        if self.drawing:
            p = self.toMapCoordinates(e.pos())
            self.points.append(QgsPointXY(p))
            self.rb.addPoint(p, True)

    def canvasReleaseEvent(self, e):
        if e.button() == Qt.RightButton:
            self._clear()
            self.cb(None)
            return
        if e.button() == Qt.LeftButton and self.drawing:
            pts = list(self.points)
            self._clear()
            if len(pts) < 3:
                return
            poly = QgsGeometry.fromPolygonXY([pts])
            if not poly.isGeosValid():
                poly = poly.makeValid()
            self.cb(poly)

    def deactivate(self):
        self._clear()
        super().deactivate()
