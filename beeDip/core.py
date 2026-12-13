# -*- coding: utf-8 -*-
"""beeDip - core functions: layers, symbology, paths, photos."""
import os
import shutil
from datetime import datetime

from qgis.PyQt.QtCore import QVariant, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QImageReader, QPixmap
from qgis.core import (
    Qgis, QgsVectorDataProvider, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeatureRequest, QgsField, QgsGeometry,
    QgsMarkerSymbol, QgsPalLayerSettings, QgsProject, QgsProperty,
    QgsRuleBasedRenderer, QgsSvgMarkerSymbolLayer, QgsSymbolLayer,
    QgsTextBufferSettings, QgsTextFormat, QgsUnitTypes, QgsVectorFileWriter,
    QgsVectorLayer, QgsVectorLayerSimpleLabeling, QgsWkbTypes,
)

PLUGIN_DIR = os.path.dirname(__file__)
ICON_DIR = os.path.join(PLUGIN_DIR, "icons")

BLUE = "#0050ff"
KIND_ATTITUDE = "bed_attitude"
KIND_FAULT = "fault_data"
KINDS = (KIND_ATTITUDE, KIND_FAULT)
PROP_KIND = "beedip/kind"
RED = "#e00000"
KIND_COLOR = {KIND_ATTITUDE: BLUE, KIND_FAULT: RED}

TYPES = ["horizontal", "normal", "vertical", "overturned"]
FAULT_TYPES = ["normal", "reverse", "thrust", "s.s_dextral", "s.s_sinistral"]
KINEMATICS = ["Slickensides", "Riedel", "Fibers"]
WEATHER = [("sun", "Sunny"), ("sun_cloud", "Partly cloudy"), ("cloud", "Cloudy"),
           ("rain", "Rain"), ("snow", "Snow"), ("wind", "Wind")]

DIP_BIN = 5                                   # step (degrees) of the Dip classes for the tick length
TICK_MAX, TICK_MIN = 25.0, 6.0                # tick length (SVG units) at 0 and 89 degrees
FAULT_TICK_MAX, FAULT_TICK_MIN = 22.5, 5.5     # "reverse" tick: slightly shorter than the bedding one
SIZE_EXPR = "scale_linear(@map_scale, 250, 50000, 12, 6)"   # symbol size (mm) as a function of map scale


def icon_path(name):
    return os.path.join(ICON_DIR, name + ".svg")


def icon(name):
    return QIcon(icon_path(name))


def fault_icon_name(typ):
    return "ftype_" + str(typ).replace(".", "")


# ----------------------------------------------------------------------------
# Percorsi
# ----------------------------------------------------------------------------
def project_dir():
    """Folder containing the .qgz file (None if the project is not saved)."""
    p = QgsProject.instance().absolutePath()
    return p if p else None


def kind_dir(kind=KIND_ATTITUDE):
    return os.path.join(project_dir(), kind)


def make_rel(path):
    """Path relative to the project folder (if inside it), otherwise absolute."""
    base = project_dir()
    if not path:
        return ""
    if base:
        try:
            rel = os.path.relpath(path, base)
            if not rel.startswith(".."):
                return rel.replace("\\", "/")
        except ValueError:
            pass
    return path


def resolve_path(path):
    if not path:
        return ""
    if os.path.isabs(path):
        return path
    base = project_dir() or ""
    return os.path.normpath(os.path.join(base, path))


def split_photos(value):
    if not value or str(value) == "NULL":
        return []
    return [p.strip() for p in str(value).split(";") if p.strip()]


def copy_photos(sources, kind=KIND_ATTITUDE):
    """Copia le foto in <kind>/photos e restituisce i percorsi relativi al progetto."""
    dest = os.path.join(kind_dir(kind), "photos")
    os.makedirs(dest, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = []
    for i, src in enumerate(sources, 1):
        name = "{}_{:02d}_{}".format(stamp, i, os.path.basename(src))
        target = os.path.join(dest, name)
        n = 1
        while os.path.exists(target):
            n += 1
            target = os.path.join(dest, "{}_{}_{}".format(stamp, n, os.path.basename(src)))
        shutil.copy2(src, target)
        out.append(make_rel(target))
    return out


def make_thumb(path, size=96):
    """Miniatura veloce (rispetta l'orientamento EXIF). Restituisce QPixmap (eventualmente nullo)."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    sz = reader.size()
    if sz.isValid():
        sz.scale(size, size, Qt.KeepAspectRatio)
        reader.setScaledSize(sz)
    img = reader.read()
    if img.isNull():
        return QPixmap()
    return QPixmap.fromImage(img)


# ----------------------------------------------------------------------------
# Layer
# ----------------------------------------------------------------------------
COMMON_HEAD = [("id", QVariant.Int), ("locality", QVariant.String), ("date", QVariant.Date),
               ("surveyor", QVariant.String), ("weather", QVariant.String),
               ("lat", QVariant.Double), ("lon", QVariant.Double)]   # WGS84, filled automatically
COMMON_TAIL = [("note", QVariant.String), ("file", QVariant.String), ("photo", QVariant.String),
               ("mode", QVariant.String),        # "remote" = 3-point camera method; empty = direct measurement
               ("decl", QVariant.Double),        # magnetic declination added to the azimuths (deg, east +); EMPTY = not applied (magnetic north)
               ("gps_acc", QVariant.Double),     # horizontal accuracy of the GPS fix (m), filled by the app
               ("alt", QVariant.Double)]         # altitude (m), filled by the app


def field_defs(kind):
    if kind == KIND_FAULT:
        data = [("strike", QVariant.Int), ("dip_dir", QVariant.Int), ("dip", QVariant.Int),
                ("type", QVariant.String), ("kinematic", QVariant.String),
                ("k_azimuth", QVariant.Int), ("k_plunge", QVariant.Int), ("displacement", QVariant.Double)]
    else:
        data = [("dip_dir", QVariant.Int), ("dip", QVariant.Int), ("type", QVariant.String)]
    return COMMON_HEAD + data + COMMON_TAIL


ALIASES = {"locality": "Locality", "date": "Date", "surveyor": "Surveyor", "weather": "Weather",
           "strike": "Strike", "dip_dir": "Dip_direction", "dip": "Dip", "type": "Type",
           "kinematic": "Kinematic", "k_azimuth": "K_azimuth", "k_plunge": "K_plunge", "lat": "Lat", "lon": "Lon", "displacement": "Displacement (cm)",
           "note": "Note", "file": "File", "photo": "Photo", "mode": "Mode",
           "decl": "Declination (deg)", "gps_acc": "GPS accuracy (m)", "alt": "Altitude (m)"}


def find_layer(kind=KIND_ATTITUDE):
    """Find the beeDip layer of the requested kind in the project."""
    for lyr in QgsProject.instance().mapLayers().values():
        if isinstance(lyr, QgsVectorLayer) and lyr.customProperty(PROP_KIND) == kind:
            return lyr
    return None


def beedip_layers():
    return [l for l in QgsProject.instance().mapLayers().values()
            if isinstance(l, QgsVectorLayer) and l.customProperty(PROP_KIND)]


def get_or_create_layer(kind):
    """Restituisce (layer, creato_ora). Crea gpkg, simbologia e lo aggiunge al progetto se serve."""
    lyr = find_layer(kind)
    if lyr is not None:
        return lyr, False

    folder = kind_dir(kind)
    os.makedirs(folder, exist_ok=True)
    gpkg = os.path.join(folder, kind + ".gpkg")
    created = False

    if not os.path.exists(gpkg):
        crs = QgsProject.instance().crs()
        mem = QgsVectorLayer("Point", "tmp", "memory")
        mem.setCrs(crs)
        mem.dataProvider().addAttributes([QgsField(n, t) for n, t in field_defs(kind)])
        mem.updateFields()
        opts = QgsVectorFileWriter.SaveVectorOptions()
        opts.driverName = "GPKG"
        opts.layerName = kind
        opts.fileEncoding = "UTF-8"
        res = QgsVectorFileWriter.writeAsVectorFormatV3(
            mem, gpkg, QgsProject.instance().transformContext(), opts)
        if res[0] != QgsVectorFileWriter.NoError:
            raise RuntimeError("Unable to create the layer: {}".format(res[1]))
        created = True

    lyr = QgsVectorLayer("{}|layername={}".format(gpkg, kind), kind, "ogr")
    if not lyr.isValid():
        raise RuntimeError("Invalid layer: " + gpkg)
    lyr.setCustomProperty(PROP_KIND, kind)
    apply_style(lyr, kind)
    QgsProject.instance().addMapLayer(lyr)
    return lyr, created


def fill_latlon(layer, feat):
    """Write the WGS84 coordinates of the point into the fields "lat" and "lon"."""
    if feat.fields().indexOf("lat") < 0 or feat.fields().indexOf("lon") < 0:
        return
    g = feat.geometry()
    if g is None or g.isNull():
        return
    p = g.asPoint()
    try:
        p = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                   QgsProject.instance()).transform(p)
    except Exception:
        return
    feat["lat"] = round(p.y(), 7)
    feat["lon"] = round(p.x(), 7)


def next_id(layer):
    idx = layer.fields().indexOf("id")
    val = layer.maximumValue(idx)
    try:
        return int(val) + 1
    except (TypeError, ValueError):
        return 1


# ----------------------------------------------------------------------------
# Simbologia
# ----------------------------------------------------------------------------
HALO = "#ffffff"
HALO_G = 3.5     # growth (SVG units) of the white halo per side


def _svg(body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" '
            'viewBox="0 0 100 100">{}</svg>'.format(body))


def _ln(x1, y1, x2, y2, col, g=0.0, s=5):
    cap = "round" if g else "butt"
    return ('<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="{}" stroke-width="{}" '
            'stroke-linecap="{}"/>'.format(x1, y1, x2, y2, col, s + 2 * g, cap))


def _poly(points, col, g=0.0):
    pts = " ".join("{},{}".format(x, y) for x, y in points)
    stroke = ' stroke="{}" stroke-width="{}" stroke-linejoin="round"'.format(col, 2 * g) if g else ""
    return '<polygon points="{}" fill="{}"{}/>'.format(pts, col, stroke)


def tick_length(dip, tmax=TICK_MAX, tmin=TICK_MIN):
    """Tick length: maximum at 0 degrees, minimum at 89 degrees."""
    d = max(0.0, min(89.0, float(dip)))
    return tmax - (tmax - tmin) * d / 89.0


def _arrow(x, y0, y1, col, g):
    """Freccia verticale sottile da y0 a y1 (punta in y1)."""
    sgn = 1 if y1 > y0 else -1
    yb = y1 - sgn * 9
    return (_ln(x, y0, x, yb, col, g, 3) +
            _poly([(x - 5.5, yb), (x + 5.5, yb), (x, y1)], col, g))


def _shapes(kind, typ, dip, col, g):
    """Symbol shapes in colour `col`, enlarged by `g` (for the halo)."""
    base = _ln(25, 50, 75, 50, col, g)
    tmax, tmin = (TICK_MAX, TICK_MIN) if kind == KIND_ATTITUDE else (FAULT_TICK_MAX, FAULT_TICK_MIN)
    tick = _ln(50, 50, 50, round(50 - tick_length(dip, tmax, tmin), 2), col, g)
    if kind == KIND_ATTITUDE:
        if typ == "horizontal":
            return _ln(28, 50, 72, 50, col, g) + _ln(50, 28, 50, 72, col, g)
        if typ == "vertical":
            return base + '<circle cx="50" cy="44" r="{}" fill="{}"/>'.format(6 + g, col)
        out = base + tick
        if typ == "overturned":
            out += ('<path d="M 37 50 A 6.5 6.5 0 0 0 50 50" fill="none" stroke="{}" '
                    'stroke-width="{}"/>'.format(col, 5 + 2 * g))
        return out
    # --- faglie ---
    if typ == "normal":
        return base + '<rect x="{}" y="{}" width="{}" height="{}" fill="{}"/>'.format(
            43.5 - g, 37 - g, 13 + 2 * g, 13 + 2 * g, col)
    if typ == "thrust":
        return base + _poly([(41, 50), (59, 50), (50, 35)], col, g)
    if typ == "reverse":
        return base + tick
    # strike-slip: vertical line (north up) with two opposite side arrows
    dx = typ == "s.s_dextral"
    east = _arrow(64, 36, 66, col, g) if dx else _arrow(64, 66, 36, col, g)
    west = _arrow(36, 64, 34, col, g) if dx else _arrow(36, 34, 64, col, g)
    return _ln(50, 20, 50, 80, col, g) + east + west


def svg_for(kind, typ, dip=0):
    """100x100 SVG with white halo: enlarged white shapes first, then the coloured ones."""
    col = KIND_COLOR[kind]
    return _svg(_shapes(kind, typ, dip, HALO, HALO_G) + _shapes(kind, typ, dip, col, 0))


def _bins():
    lo = 0
    while lo < 90:
        hi = lo + DIP_BIN
        yield lo, hi, (lo + hi) / 2.0 if hi < 90 else 87.0
        lo = hi


def symbol_plan(kind):
    """List of (type, dip_class|None, angle_field) of the symbols to generate."""
    if kind == KIND_ATTITUDE:
        plan = [("horizontal", None, "dip_dir"), ("vertical", None, "dip_dir")]
        plan += [(t, lo, "dip_dir") for t in ("normal", "overturned") for lo, _h, _m in _bins()]
    else:
        plan = [("normal", None, "dip_dir"), ("thrust", None, "dip_dir"),
                ("s.s_dextral", None, "strike"), ("s.s_sinistral", None, "strike")]
        plan += [("reverse", lo, "dip_dir") for lo, _h, _m in _bins()]
    return plan


def _svg_name(typ, lo):
    t = typ.replace(".", "")
    return "{}.svg".format(t) if lo is None else "{}_{:02d}.svg".format(t, lo)


def generate_symbols(kind):
    folder = os.path.join(kind_dir(kind), "symbols")
    os.makedirs(folder, exist_ok=True)
    mids = {lo: mid for lo, _h, mid in _bins()}
    files = {}
    for typ, lo, _ang in symbol_plan(kind):
        p = os.path.join(folder, _svg_name(typ, lo))
        with open(p, "w", encoding="utf-8") as f:
            f.write(svg_for(kind, typ, mids.get(lo, 0)))
        files[(typ, lo)] = p
    return files


def _marker(svg_path, angle_field):
    sl = QgsSvgMarkerSymbolLayer(svg_path)
    sl.setSize(8)
    sl.setSizeUnit(QgsUnitTypes.RenderMillimeters)
    sl.setDataDefinedProperty(QgsSymbolLayer.PropertyAngle, QgsProperty.fromField(angle_field))
    sl.setDataDefinedProperty(QgsSymbolLayer.PropertySize, QgsProperty.fromExpression(SIZE_EXPR))
    return QgsMarkerSymbol([sl])


def apply_style(layer, kind):
    files = generate_symbols(kind)
    root = QgsRuleBasedRenderer.Rule(None)
    bins = {lo: hi for lo, hi, _m in _bins()}
    for typ, lo, ang in symbol_plan(kind):
        if lo is None:
            expr, label = "\"type\" = '{}'".format(typ), typ
        else:
            cond = "\"dip\" >= {}".format(lo) + ("" if bins[lo] >= 90 else " AND \"dip\" < {}".format(bins[lo]))
            expr, label = "\"type\" = '{}' AND {}".format(typ, cond), "{} {}-{}".format(typ, lo, min(bins[lo], 90))
        root.appendChild(QgsRuleBasedRenderer.Rule(_marker(files[(typ, lo)], ang), 0, 0, expr, label))
    layer.setRenderer(QgsRuleBasedRenderer(root))

    pal = QgsPalLayerSettings()
    if kind == KIND_ATTITUDE:
        pal.fieldName = "CASE WHEN \"type\" IN ('normal','overturned') THEN to_string(\"dip\") END"
    else:
        pal.fieldName = ("CASE WHEN \"type\" IN ('normal','reverse','thrust') THEN "
                         "to_string(\"dip_dir\") || '/' || to_string(\"dip\") END")
    pal.isExpression = True
    pal.placement = Qgis.LabelPlacement.AroundPoint
    pal.dist = 4
    fmt = QgsTextFormat()
    fmt.setSize(9)
    fmt.setColor(QColor(KIND_COLOR[kind]))
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(0.8)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    pal.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    layer.setLabelsEnabled(True)

    for name, alias in ALIASES.items():
        i = layer.fields().indexOf(name)
        if i >= 0:
            layer.setFieldAlias(i, alias)


def migrate_fields(layer):
    """Update layers created by older versions (values already entered are kept):
    - fault_data: field "azimuth" renamed to "strike";
    - all beeDip layers: new last fields "mode" (TEXT), "decl", "gps_acc", "alt" (REAL)."""
    kind = layer.customProperty(PROP_KIND)
    if kind not in KINDS:
        return
    prov = layer.dataProvider()
    try:
        fields = layer.fields()
        i = fields.indexOf("azimuth")
        if kind == KIND_FAULT and i >= 0 and fields.indexOf("strike") < 0:
            if prov.capabilities() & QgsVectorDataProvider.RenameAttributes:
                prov.renameAttributes({i: "strike"})
            else:
                prov.addAttributes([QgsField("strike", QVariant.Int)])
                layer.updateFields()
                j = layer.fields().indexOf("strike")
                prov.changeAttributeValues({f.id(): {j: f["azimuth"]} for f in layer.getFeatures()})
            layer.updateFields()
        tail = [("mode", QVariant.String), ("decl", QVariant.Double), ("gps_acc", QVariant.Double), ("alt", QVariant.Double)]
        add = [QgsField(n, t) for n, t in tail if layer.fields().indexOf(n) < 0]
        if add:
            prov.addAttributes(add)
            layer.updateFields()
        new = [("lat", QVariant.Double), ("lon", QVariant.Double)]
        if kind == KIND_FAULT:
            new.append(("displacement", QVariant.Double))
        missing = [(n, t) for n, t in new if layer.fields().indexOf(n) < 0]
        if missing:
            prov.addAttributes([QgsField(n, t) for n, t in missing])
            layer.updateFields()
            if any(n in ("lat", "lon") for n, _t in missing):      # fill the coordinates of existing points
                li, lo = layer.fields().indexOf("lat"), layer.fields().indexOf("lon")
                changes = {}
                for f in layer.getFeatures():
                    fill_latlon(layer, f)
                    changes[f.id()] = {li: f["lat"], lo: f["lon"]}
                if changes:
                    prov.changeAttributeValues(changes)
        for name in ("mode", "decl", "gps_acc", "alt", "lat", "lon", "displacement"):
            j = layer.fields().indexOf(name)
            if j >= 0:
                layer.setFieldAlias(j, ALIASES[name])
    finally:
        layer.updateFields()


def refresh_symbols(layer):
    """Regenerate the symbol SVGs (also in existing projects) and refresh the map."""
    kind = layer.customProperty(PROP_KIND)
    if kind in KINDS:
        migrate_fields(layer)
        apply_style(layer, kind)   # regenerates the SVGs and rebuilds the renderer
    try:
        from qgis.core import QgsApplication
        QgsApplication.svgCache().clear()
    except Exception:
        pass
    layer.triggerRepaint()


# ----------------------------------------------------------------------------
# Nearest toponym
# ----------------------------------------------------------------------------
NAME_FIELDS = ("name", "nome", "toponimo", "toponym", "localita", "località", "loc_name",
               "denominazione", "place_name", "label", "nom")


def nearest_toponym(point, canvas_crs):
    """Look in the visible vector layers of the project for the toponym nearest to `point`."""
    proj = QgsProject.instance()
    root = proj.layerTreeRoot()
    best = None
    for lyr in proj.mapLayers().values():
        if not isinstance(lyr, QgsVectorLayer) or lyr.customProperty(PROP_KIND):
            continue
        node = root.findLayer(lyr.id())
        if node is not None and not node.isVisible():
            continue
        names = [f.name() for f in lyr.fields() if f.name().lower() in NAME_FIELDS]
        if not names:
            continue
        try:
            p = QgsCoordinateTransform(canvas_crs, lyr.crs(), proj).transform(point)
        except Exception:
            continue
        unit = lyr.crs().mapUnits()
        r = 0.05 if unit == QgsUnitTypes.DistanceDegrees else (16400 if unit == QgsUnitTypes.DistanceFeet else 5000)
        req = QgsFeatureRequest().setFilterRect(
            QgsGeometry.fromPointXY(p).buffer(r, 4).boundingBox()).setLimit(500)
        pg = QgsGeometry.fromPointXY(p)
        is_pt = lyr.geometryType() == QgsWkbTypes.PointGeometry
        for f in lyr.getFeatures(req):
            g = f.geometry()
            if g is None or g.isNull():
                continue
            val = next((str(f[n]) for n in names if f[n] not in (None, "") and str(f[n]) != "NULL"), None)
            if not val:
                continue
            key = (0 if is_pt else 1, g.distance(pg))
            if best is None or key < best[0]:
                best = (key, val)
    return best[1] if best else ""
