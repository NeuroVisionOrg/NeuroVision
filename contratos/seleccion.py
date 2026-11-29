"""Seleccion espacial y semillas para la preparacion de una ROI."""

from contratos.imagen import ROISelection, SeedSelection
from contratos.volumen import ROI3DSelection, Seed3DSelection

type Selection = tuple[ROISelection, SeedSelection] | tuple[ROI3DSelection, Seed3DSelection]
