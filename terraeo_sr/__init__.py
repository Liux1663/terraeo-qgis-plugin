# -*- coding: utf-8 -*-
"""TerraEO 1.0m Super-Resolution QGIS 3.x Plugin entry point."""


def classFactory(iface):
    from .terraeo_plugin import TerraEOPlugin
    return TerraEOPlugin(iface)
