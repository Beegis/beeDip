# beeDip

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25480866.svg)](https://doi.org/10.5281/zenodo.25480866)

**Field measurements of bedding and faults as QGIS point layers** – part of [BeeGis](https://beegis.it), a free suite of QGIS plugins for geological field mapping.

beeDip records orientation measurements (bedding and faults) in QGIS point layers stored next to the project (.qgz), drawn with geological symbols scaled to the map. Each measurement has a data sheet with photos and attached files; a lasso table and an eraser help to review and edit the data.

## Requirements
- QGIS 3.40 or later (tested on QGIS 3.40 and 3.44 LTR)
- Windows, macOS or Linux; a tablet PC with GPS is recommended in the field

## Installation
1. Download `beeDip-0.3.3.zip` from the [Releases](https://github.com/Beegis/beeDip/releases) page (or from [beegis.it](https://beegis.it)).
2. In QGIS: *Plugins > Manage and Install Plugins > Install from ZIP*, choose the file and press *Install Plugin*.
3. Save the QGIS project (.qgz) before using the plugin: the data are written in folders next to the project file.

More details are in [`beeDip/README.md`](beeDip/README.md) where available.

## The BeeGis plugins
[beeRock](https://github.com/Beegis/beeRock) · [beeDip](https://github.com/Beegis/beeDip) · [beePic](https://github.com/Beegis/beePic) · [beeBook](https://github.com/Beegis/beeBook) · [beeHand](https://github.com/Beegis/beeHand)

## How to cite
If you use beeDip in your work, please cite the software archive on Zenodo and the BeeGis article (in preparation):

> De Donatis, M. (2026). *beeDip* (version 0.3.3) [QGIS plugin]. Zenodo. https://doi.org/10.5281/zenodo.25480867

The DOI https://doi.org/10.5281/zenodo.25480866 always points to the latest version. Citation details are in [`CITATION.cff`](CITATION.cff); on GitHub use *Cite this repository*.

## Bug reports and ideas
Please open an [issue](https://github.com/Beegis/beeDip/issues) or write to info@beegis.it.

## Licence
beeDip is free software released under the GNU General Public License v3.0 or later (see [LICENSE](LICENSE)).

Conceived, developed and tested by Mauro De Donatis (Department of Pure and Applied Sciences (DiSPeA), University of Urbino Carlo Bo, Italy).
