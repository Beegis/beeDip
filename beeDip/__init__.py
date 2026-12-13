# -*- coding: utf-8 -*-
def classFactory(iface):
    from .bee_dip import BeeDip
    return BeeDip(iface)
