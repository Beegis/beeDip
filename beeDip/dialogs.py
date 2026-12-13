# -*- coding: utf-8 -*-
"""beeDip - windows: data entry, data sheet, photo viewer, table."""
import csv
import os

from qgis.PyQt.QtCore import QDate, QSize, Qt, QUrl
from qgis.PyQt.QtGui import QDesktopServices, QDoubleValidator, QIcon, QImageReader, QPixmap
from qgis.PyQt.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QDateEdit, QDialog, QFileDialog, QFormLayout,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
    QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)
from qgis.core import (
    QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject,
)

from .core import (
    BLUE, FAULT_TYPES, KIND_ATTITUDE, KIND_COLOR, KIND_FAULT, KINEMATICS, PROP_KIND, TYPES,
    WEATHER, fault_icon_name, icon, make_rel, make_thumb, project_dir, resolve_path,
    split_photos,
)

DELETE_CODE = 2
IMG_FILTER = "Images (*.jpg *.jpeg *.png *.tif *.tiff *.bmp *.gif *.webp *.heic);;All files (*)"

STYLE = """
QDialog { background: #f6f8fc; }
QGroupBox { background: white; border: 1px solid #cfd8e8; border-radius: 8px;
            margin-top: 14px; padding: 10px 8px 8px 8px; font-weight: bold; color: %s; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; }
QToolButton { border: 1px solid #cfd8e8; border-radius: 6px; background: #fafbfe; padding: 3px; }
QToolButton:checked { background: #dbe6ff; border: 2px solid %s; }
QToolButton:hover { background: #eef3ff; }
QPushButton { padding: 5px 12px; border-radius: 5px; border: 1px solid #b9c6e0; background: #fff; }
QPushButton:hover { background: #eef3ff; }
QPushButton#ok { background: %s; color: white; font-weight: bold; border: none; }
QPushButton#del { color: #b00020; }
""" % (BLUE, BLUE, BLUE)


def open_path(path):
    if path and os.path.exists(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
    else:
        QMessageBox.warning(None, "beeDip", "File not found:\n{}".format(path))


# ----------------------------------------------------------------------------
class ImageViewer(QDialog):
    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.setWindowTitle(os.path.basename(path))
        self.path = path
        self.resize(900, 700)
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        self.pix = QPixmap.fromImage(reader.read())
        self.fit = True
        self.zoom = 1.0

        self.label = QLabel(alignment=Qt.AlignCenter)
        self.scroll = QScrollArea()
        self.scroll.setWidget(self.label)
        self.scroll.setAlignment(Qt.AlignCenter)

        bar = QHBoxLayout()
        for text, fn in (("Fit", self._fit), ("100%", self._one), ("+", lambda: self._zoom(1.25)),
                         ("−", lambda: self._zoom(0.8)), ("Open with default program",
                                                          lambda: open_path(self.path))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch()
        lay = QVBoxLayout(self)
        lay.addLayout(bar)
        lay.addWidget(self.scroll)
        self._render()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.fit:
            self._render()

    def _fit(self):
        self.fit = True
        self._render()

    def _one(self):
        self.fit, self.zoom = False, 1.0
        self._render()

    def _zoom(self, f):
        if self.fit:
            self.zoom = self._fit_factor()
        self.fit = False
        self.zoom = max(0.05, min(8.0, self.zoom * f))
        self._render()

    def _fit_factor(self):
        if self.pix.isNull():
            return 1.0
        vp = self.scroll.viewport().size()
        return min(vp.width() / self.pix.width(), vp.height() / self.pix.height())

    def _render(self):
        if self.pix.isNull():
            self.label.setText("Unable to read the image")
            return
        f = self._fit_factor() if self.fit else self.zoom
        self.label.setPixmap(self.pix.scaled(int(self.pix.width() * f), int(self.pix.height() * f),
                                             Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.label.adjustSize()


# ----------------------------------------------------------------------------
class AttitudeDialog(QDialog):
    """Entry / edit of a bedding or fault measurement."""

    def __init__(self, parent, locality="", surveyor="", feature=None, kind=KIND_ATTITUDE):
        super().__init__(parent)
        self.kind = kind
        self.is_fault = kind == KIND_FAULT
        self.setWindowTitle("beeDip · {}".format("Fault" if self.is_fault else "Bedding")
                            + (" (edit)" if feature else ""))
        self.setStyleSheet(STYLE.replace(BLUE, KIND_COLOR[kind]))
        self.setMinimumWidth(680 if self.is_fault else 560)
        self.editing = feature is not None

        lay = QVBoxLayout(self)

        # --- 1. Metadata ---------------------------------------------------
        g1 = QGroupBox("1 · Metadata")
        f1 = QFormLayout(g1)
        self.locality = QLineEdit(locality)
        self.locality.setPlaceholderText("Toponym (read from the map, editable)")
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd/MM/yyyy")
        self.surveyor = QLineEdit(surveyor)
        self.surveyor.setPlaceholderText("First and last name")
        wrow = QHBoxLayout()
        self.wbtn = {}
        for key, label in WEATHER:
            b = QToolButton()
            b.setCheckable(True)
            b.setIcon(icon("w_" + key))
            b.setIconSize(QSize(30, 30))
            b.setToolTip(label)
            self.wbtn[key] = b
            wrow.addWidget(b)
        wrow.addStretch()
        f1.addRow("Locality", self.locality)
        f1.addRow("Date", self.date)
        f1.addRow("Surveyor", self.surveyor)
        f1.addRow("Weather", wrow)
        lay.addWidget(g1)

        # --- 2. Dati ---------------------------------------------------------
        g2 = QGroupBox("2 · Data")
        f2 = QFormLayout(g2)

        def spin(hi):
            sp = QSpinBox()
            sp.setRange(0, hi)
            sp.setSuffix(" °")
            return sp

        self.dip_dir = spin(360)
        self.dip = spin(90)
        trow = QHBoxLayout()
        self.tgroup = QButtonGroup(self)
        self.tgroup.setExclusive(True)
        self.tbtn = {}
        for typ in (FAULT_TYPES if self.is_fault else TYPES):
            b = QToolButton()
            b.setCheckable(True)
            b.setIcon(icon(fault_icon_name(typ) if self.is_fault else "type_" + typ))
            b.setIconSize(QSize(44, 44))
            b.setText(typ)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setMinimumWidth(100 if self.is_fault else 100)
            self.tgroup.addButton(b)
            self.tbtn[typ] = b
            trow.addWidget(b)
            b.clicked.connect(lambda _c, t=typ: self._type_changed(t))
        if self.is_fault:
            self.strike = spin(360)
            self.kinematic = QComboBox()
            self.kinematic.addItems([""] + KINEMATICS)   # empty entry = no choice
            self.k_azimuth = spin(360)
            self.k_plunge = spin(90)
            self.displacement = QLineEdit()
            self.displacement.setPlaceholderText("cm (optional)")
            self.displacement.setValidator(QDoubleValidator(0.0, 1e7, 2, self.displacement))
            f2.addRow("Strike", self.strike)
        f2.addRow("Dip_direction", self.dip_dir)
        f2.addRow("Dip", self.dip)
        f2.addRow("Type", trow)
        if self.is_fault:
            f2.addRow("Kinematic", self.kinematic)
            f2.addRow("K_azimuth", self.k_azimuth)
            f2.addRow("K_plunge", self.k_plunge)
            f2.addRow("Displacement (cm)", self.displacement)
        lay.addWidget(g2)

        # --- 3. Informazioni -------------------------------------------------
        g3 = QGroupBox("3 · Information")
        f3 = QFormLayout(g3)
        self.note = QPlainTextEdit()
        self.note.setFixedHeight(70)
        self.note.setPlaceholderText("Notes (max 300 characters)")
        self.counter = QLabel("0/300")
        self.counter.setAlignment(Qt.AlignRight)
        self.note.textChanged.connect(self._note_changed)
        nbox = QVBoxLayout()
        nbox.addWidget(self.note)
        nbox.addWidget(self.counter)

        self.file = QLineEdit()
        self.file.setReadOnly(True)
        self.file.setPlaceholderText("No file")
        b_browse = QPushButton("Browse…")
        b_open = QPushButton("Open")
        b_clear = QPushButton("✕")
        b_clear.setFixedWidth(30)
        b_browse.clicked.connect(self._pick_file)
        b_open.clicked.connect(lambda: self.file.text() and open_path(resolve_path(self.file.text())))
        b_clear.clicked.connect(self.file.clear)
        frow = QHBoxLayout()
        for w in (self.file, b_browse, b_open, b_clear):
            frow.addWidget(w)

        self.photos = QListWidget()
        self.photos.setViewMode(QListWidget.IconMode)
        self.photos.setIconSize(QSize(96, 96))
        self.photos.setResizeMode(QListWidget.Adjust)
        self.photos.setMovement(QListWidget.Static)
        self.photos.setFixedHeight(125)
        self.photos.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.photos.itemDoubleClicked.connect(self._view_photo)
        b_add = QPushButton("Add photos…")
        b_rem = QPushButton("Remove selected")
        b_add.clicked.connect(self._add_photos)
        b_rem.clicked.connect(self._remove_photos)
        prow = QHBoxLayout()
        prow.addWidget(b_add)
        prow.addWidget(b_rem)
        prow.addStretch()
        pbox = QVBoxLayout()
        pbox.addWidget(self.photos)
        pbox.addLayout(prow)

        f3.addRow("Note", nbox)
        f3.addRow("File", frow)
        f3.addRow("Photo", pbox)
        lay.addWidget(g3)

        # --- pulsanti --------------------------------------------------------
        brow = QHBoxLayout()
        if self.editing:
            bd = QPushButton("Delete point")
            bd.setObjectName("del")
            bd.clicked.connect(self._delete)
            brow.addWidget(bd)
        brow.addStretch()
        bc = QPushButton("Cancel")
        bc.clicked.connect(self.reject)
        bo = QPushButton("Save measurement")
        bo.setObjectName("ok")
        bo.setDefault(True)
        bo.clicked.connect(self._accept)
        brow.addWidget(bc)
        brow.addWidget(bo)
        lay.addLayout(brow)

        self._type_changed("normal", initial=True)
        self.tbtn["normal"].setChecked(True)
        if feature is not None:
            self._load(feature)

    # -- logica -------------------------------------------------------------
    def current_type(self):
        for t, b in self.tbtn.items():
            if b.isChecked():
                return t
        return None

    def _type_changed(self, typ, initial=False):
        if self.is_fault:
            return
        if typ == "horizontal":
            self.dip_dir.setValue(0)
            self.dip.setValue(0)
            self.dip_dir.setEnabled(False)
            self.dip.setEnabled(False)
        elif typ == "vertical":
            self.dip.setValue(90)
            self.dip_dir.setEnabled(True)
            self.dip.setEnabled(False)
        else:
            self.dip_dir.setEnabled(True)
            self.dip.setEnabled(True)
            if self.dip.value() >= 90:
                self.dip.setValue(89)

    def _note_changed(self):
        txt = self.note.toPlainText()
        if len(txt) > 300:
            self.note.blockSignals(True)
            self.note.setPlainText(txt[:300])
            c = self.note.textCursor()
            c.movePosition(c.End)
            self.note.setTextCursor(c)
            self.note.blockSignals(False)
            txt = txt[:300]
        self.counter.setText("{}/300".format(len(txt)))

    def _pick_file(self):
        start = project_dir() or ""
        p, _ = QFileDialog.getOpenFileName(self, "Choose file", start)
        if p:
            self.file.setText(make_rel(p))

    def _add_photo_item(self, path, new):
        full = resolve_path(path)
        it = QListWidgetItem(os.path.basename(path)[:22])
        pm = make_thumb(full, 96)
        if not pm.isNull():
            it.setIcon(QIcon(pm))
        it.setToolTip(path)
        it.setData(Qt.UserRole, path)
        it.setData(Qt.UserRole + 1, new)
        self.photos.addItem(it)

    def _add_photos(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Choose photos", "", IMG_FILTER)
        for p in files:
            self._add_photo_item(p, True)

    def _remove_photos(self):
        for it in self.photos.selectedItems():
            self.photos.takeItem(self.photos.row(it))

    def _view_photo(self, item):
        ImageViewer(resolve_path(item.data(Qt.UserRole)), self).exec_()

    def _load(self, f):
        def val(name):
            v = f[name]
            return "" if v is None or str(v) == "NULL" else v

        self.locality.setText(str(val("locality")))
        d = f["date"]
        if isinstance(d, QDate) and d.isValid():
            self.date.setDate(d)
        self.surveyor.setText(str(val("surveyor")))
        keys = [k.strip() for k in str(val("weather")).split(",") if k.strip()]
        for k, b in self.wbtn.items():
            b.setChecked(k in keys)
        typ = str(val("type")) or "normal"
        if typ in self.tbtn:
            self.tbtn[typ].setChecked(True)
            self._type_changed(typ)
        try:
            self.dip_dir.setValue(int(val("dip_dir") or 0))
            self.dip.setValue(int(val("dip") or 0))
            if self.is_fault:
                self.strike.setValue(int(val("strike") or 0))
                self.k_azimuth.setValue(int(val("k_azimuth") or 0))
                self.k_plunge.setValue(int(val("k_plunge") or 0))
                d = val("displacement")
                self.displacement.setText("" if d == "" else "{:g}".format(float(d)))
        except (TypeError, ValueError):
            pass
        if self.is_fault:
            i = self.kinematic.findText(str(val("kinematic")))
            if i >= 0:
                self.kinematic.setCurrentIndex(i)
        self.note.setPlainText(str(val("note")))
        self.file.setText(str(val("file")))
        for p in split_photos(f["photo"]):
            self._add_photo_item(p, False)

    def _delete(self):
        if QMessageBox.question(self, "beeDip", "Permanently delete this point?") == QMessageBox.Yes:
            self.done(DELETE_CODE)

    def _accept(self):
        typ = self.current_type()
        if typ is None:
            QMessageBox.warning(self, "beeDip", "Select the type (Type).")
            return
        if not self.is_fault and typ in ("normal", "overturned") and self.dip.value() > 89:
            QMessageBox.warning(self, "beeDip", "For 'normal' and 'overturned' the Dip must be 0–89°.")
            return
        self.accept()

    def _displacement(self):
        """Displacement in cm: a number, or None when the field is left empty."""
        try:
            return float(self.displacement.text().replace(",", "."))
        except ValueError:
            return None

    def values(self):
        """Dictionary of the attributes (new photos are still the original paths)."""
        photos = [(self.photos.item(i).data(Qt.UserRole), bool(self.photos.item(i).data(Qt.UserRole + 1)))
                  for i in range(self.photos.count())]
        extra = {}
        if self.is_fault:
            extra = {"strike": self.strike.value(), "kinematic": self.kinematic.currentText(),
                     "k_azimuth": self.k_azimuth.value(), "k_plunge": self.k_plunge.value(),
                     "displacement": self._displacement()}
        return {
            **extra,
            "locality": self.locality.text().strip(),
            "date": self.date.date(),
            "surveyor": self.surveyor.text().strip(),
            "weather": ",".join(k for k, b in self.wbtn.items() if b.isChecked()),
            "dip_dir": self.dip_dir.value(),
            "dip": self.dip.value(),
            "type": self.current_type(),
            "note": self.note.toPlainText()[:300],
            "file": self.file.text(),
            "photos": photos,
        }


# ----------------------------------------------------------------------------
class ThumbButton(QToolButton):
    def __init__(self, path, parent=None, size=130):
        super().__init__(parent)
        self.path = path
        pm = make_thumb(path, size)
        if not pm.isNull():
            self.setIcon(QIcon(pm))
        else:
            self.setText("n/d")
        self.setIconSize(QSize(size, size))
        self.setFixedSize(size + 14, size + 14)
        self.setToolTip(path)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda: ImageViewer(self.path, self.window()).exec_())


class InfoDialog(QDialog):
    """Data sheet of a point."""

    def __init__(self, parent, layer, feature):
        super().__init__(parent)
        self.setWindowTitle("beeDip · Data sheet")
        self.setStyleSheet(STYLE.replace(BLUE, KIND_COLOR.get(layer.customProperty(PROP_KIND), BLUE)))
        self.resize(620, 720)
        f = feature

        def val(n):
            if f.fields().indexOf(n) < 0:
                return ""
            v = f[n]
            return "" if v is None or str(v) == "NULL" else v

        typ = str(val("type"))
        kind = layer.customProperty(PROP_KIND) or KIND_ATTITUDE
        is_fault = kind == KIND_FAULT
        col = KIND_COLOR.get(kind, BLUE)
        outer = QVBoxLayout(self)

        # intestazione
        head = QHBoxLayout()
        ic = QLabel()
        if is_fault:
            ic.setPixmap(icon(fault_icon_name(typ) if typ in FAULT_TYPES else "ftype_normal").pixmap(56, 56))
            main = ("Strike {}°".format(val("strike")) if typ.startswith("s.s")
                    else "{}° / {}°".format(val("dip_dir"), val("dip")))
        else:
            ic.setPixmap(icon("type_" + typ if typ in TYPES else "type_normal").pixmap(56, 56))
            main = "{}° / {}°".format(val("dip_dir"), val("dip"))
        title = QLabel("<span style='font-size:20pt; color:{}'><b>{}</b></span><br>"
                       "<span style='color:#556'>{} · {} · point no. {}</span>".format(
                           col, main, "fault" if is_fault else "bedding", typ, val("id")))
        head.addWidget(ic)
        head.addWidget(title)
        head.addStretch()
        outer.addLayout(head)

        body = QWidget()
        bl = QVBoxLayout(body)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(body)
        outer.addWidget(scroll)

        # metadati
        g1 = QGroupBox("Metadata")
        f1 = QFormLayout(g1)
        d = f["date"]
        f1.addRow("Locality", QLabel(str(val("locality"))))
        f1.addRow("Date", QLabel(d.toString("dd/MM/yyyy") if isinstance(d, QDate) and d.isValid() else ""))
        f1.addRow("Surveyor", QLabel(str(val("surveyor"))))
        wr = QHBoxLayout()
        wnames = dict(WEATHER)
        for k in [k.strip() for k in str(val("weather")).split(",") if k.strip()]:
            l = QLabel()
            l.setPixmap(icon("w_" + k).pixmap(30, 30))
            l.setToolTip(wnames.get(k, k))
            wr.addWidget(l)
        wr.addStretch()
        f1.addRow("Weather", wr)
        bl.addWidget(g1)

        # dati
        g2 = QGroupBox("Data")
        f2 = QFormLayout(g2)
        if is_fault:
            f2.addRow("Strike", QLabel("{} °".format(val("strike"))))
        f2.addRow("Dip_direction", QLabel("{} °".format(val("dip_dir"))))
        f2.addRow("Dip", QLabel("{} °".format(val("dip"))))
        f2.addRow("Type", QLabel(typ))
        if is_fault:
            f2.addRow("Kinematic", QLabel(str(val("kinematic"))))
            f2.addRow("K_azimuth", QLabel("{} °".format(val("k_azimuth"))))
            f2.addRow("K_plunge", QLabel("{} °".format(val("k_plunge"))))
            if val("displacement") != "":
                f2.addRow("Displacement", QLabel("{:g} cm".format(float(val("displacement")))))
        if val("mode"):
            f2.addRow("Mode", QLabel(str(val("mode"))))
        if val("decl") != "":
            f2.addRow("Declination", QLabel("{:.2f} ° {}".format(abs(float(val("decl"))), "E" if float(val("decl")) >= 0 else "W")))
        elif val("gps_acc") != "" or val("alt") != "":        # a measurement from the app without declination: magnetic north
            f2.addRow("Declination", QLabel("not applied (magnetic north)"))
        if val("gps_acc") != "":
            f2.addRow("GPS accuracy", QLabel("± {:g} m".format(float(val("gps_acc")))))
        if val("alt") != "":
            f2.addRow("Altitude", QLabel("{:g} m".format(float(val("alt")))))
        geom = f.geometry()
        if geom and not geom.isNull():
            p = geom.asPoint()
            try:
                wgs = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                             QgsProject.instance()).transform(p)
                f2.addRow("Coordinates", QLabel("lat {:.6f}  lon {:.6f}  (WGS84)".format(wgs.y(), wgs.x())))
            except Exception:
                pass
        bl.addWidget(g2)

        # informazioni
        g3 = QGroupBox("Information")
        v3 = QVBoxLayout(g3)
        note = QLabel(str(val("note")) or "—")
        note.setWordWrap(True)
        note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v3.addWidget(QLabel("<b>Note</b>"))
        v3.addWidget(note)
        v3.addWidget(QLabel("<b>File</b>"))
        fp = str(val("file"))
        if fp:
            fl = QLabel("<a href='#'>{}</a>".format(fp))
            fl.setToolTip(resolve_path(fp))
            fl.linkActivated.connect(lambda _l, p=resolve_path(fp): open_path(p))
            v3.addWidget(fl)
        else:
            v3.addWidget(QLabel("—"))
        v3.addWidget(QLabel("<b>Photo</b>"))
        photos = split_photos(f["photo"])
        if photos:
            grid = QGridLayout()
            for i, rel in enumerate(photos):
                cell = QVBoxLayout()
                cell.addWidget(ThumbButton(resolve_path(rel)))
                cap = QLabel(rel)
                cap.setWordWrap(True)
                cap.setMaximumWidth(144)
                cap.setStyleSheet("color:#667; font-size:8pt;")
                cell.addWidget(cap)
                grid.addLayout(cell, i // 3, i % 3)
            v3.addLayout(grid)
        else:
            v3.addWidget(QLabel("—"))
        bl.addWidget(g3)
        bl.addStretch()

        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        outer.addWidget(close, alignment=Qt.AlignRight)


# ----------------------------------------------------------------------------
class TablePanel(QWidget):
    """Table of the selected points of a layer, exportable to CSV."""

    def __init__(self, parent, layer, features):
        super().__init__(parent)
        self.layer = layer
        self.kind = layer.customProperty(PROP_KIND) or KIND_ATTITUDE
        names = [fl.name() for fl in layer.fields() if fl.name() != "fid"]
        self.headers = names + ([] if "lat" in names and "lon" in names else ["lon_wgs84", "lat_wgs84"])
        self.rows = []
        tr = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        for f in features:
            row = []
            for n in names:
                v = f[n]
                if isinstance(v, QDate):
                    v = v.toString("dd/MM/yyyy") if v.isValid() else ""
                row.append("" if v is None or str(v) == "NULL" else v)
            if len(self.headers) > len(names):       # old layer without lat/lon fields
                try:
                    p = tr.transform(f.geometry().asPoint())
                    row += ["{:.6f}".format(p.x()), "{:.6f}".format(p.y())]
                except Exception:
                    row += ["", ""]
            self.rows.append(row)

        self.table = QTableWidget(len(self.rows), len(self.headers) + 1)
        self.table.setHorizontalHeaderLabels(["Preview"] + self.headers)
        self.table.setIconSize(QSize(64, 64))
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        pi = names.index("photo") if "photo" in names else -1
        for r, row in enumerate(self.rows):
            self.table.setRowHeight(r, 70)
            first = split_photos(row[pi])[:1] if pi >= 0 else []
            it = QTableWidgetItem()
            if first:
                pm = make_thumb(resolve_path(first[0]), 64)
                if not pm.isNull():
                    it.setIcon(QIcon(pm))
            self.table.setItem(r, 0, it)
            for c, v in enumerate(row, 1):
                self.table.setItem(r, c, QTableWidgetItem(str(v)))
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(0, 76)
        self.table.cellDoubleClicked.connect(self._dbl)

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Double-click a row to open the main photo. "
                             "Paths are relative to the project folder."))
        lay.addWidget(self.table)
        row = QHBoxLayout()
        b_csv = QPushButton("Save CSV…")
        b_csv.setObjectName("ok")
        b_csv.clicked.connect(self._save_csv)
        row.addStretch()
        row.addWidget(b_csv)
        lay.addLayout(row)

    def _dbl(self, r, _c):
        names = self.headers
        if "photo" in names:
            ph = split_photos(self.rows[r][names.index("photo")])
            if ph:
                ImageViewer(resolve_path(ph[0]), self).exec_()

    def _save_csv(self):
        from datetime import datetime
        folder = os.path.join(project_dir() or "", self.kind, "tables")
        os.makedirs(folder, exist_ok=True)
        default = os.path.join(folder, self.kind + "_{}.csv".format(datetime.now().strftime("%Y%m%d_%H%M%S")))
        path, _ = QFileDialog.getSaveFileName(self, "Save table", default, "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";", quoting=csv.QUOTE_ALL)
            w.writerow(self.headers)
            w.writerows(self.rows)
        QMessageBox.information(self, "beeDip", "Table saved:\n" + path)


class TableDialog(QDialog):
    """Tables of the selected points: one tab for each beeDip layer."""

    def __init__(self, parent, groups):
        super().__init__(parent)
        total = sum(len(f) for _l, f in groups)
        self.setWindowTitle("beeDip · Table ({} points)".format(total))
        self.setStyleSheet(STYLE)
        self.resize(1100, 560)
        lay = QVBoxLayout(self)
        if len(groups) == 1:
            lay.addWidget(TablePanel(self, *groups[0]))
        else:
            tabs = QTabWidget()
            for layer, feats in groups:
                tabs.addTab(TablePanel(self, layer, feats), "{} ({})".format(layer.name(), len(feats)))
            lay.addWidget(tabs)
        b_close = QPushButton("Close")
        b_close.clicked.connect(self.accept)
        lay.addWidget(b_close, alignment=Qt.AlignRight)
