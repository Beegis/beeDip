# beeDip (QGIS 3.40) - v0.3.3
Install: Plugins > Manage and Install Plugins > Install from ZIP > beeDip.zip.
Save the project (.qgz) before using the plugin: layers are created in its folder.
Buttons: bed_attitude, fault_data, data sheet, lasso table, eraser. The "orientation" layer is coming soon.
Faults: the former "Azimuth" field is now "Strike" (existing fault_data layers are migrated automatically).
New field "mode" (last column, TEXT) in bed_attitude and fault_data: "remote" = 3-point camera measurement from the beeDip app, empty = direct measurement. Existing layers get the column automatically.
Also new: "lat"/"lon" (WGS84, filled automatically) in both layers and "displacement" (cm) in fault_data, in the same column order as the beeDip app.


## 0.3.3
- New fields at the end of every layer, filled by the beeClino app: `decl` (magnetic declination added to the azimuths, degrees, east positive; empty = not applied, i.e. magnetic north), `gps_acc` (GPS accuracy, m) and `alt` (altitude, m). Existing layers receive them automatically.
- The data sheet shows them.
