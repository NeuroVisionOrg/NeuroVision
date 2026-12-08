"""Operaciones de resultados que Servicios ofrece a Control."""

from .exportacion import exportar_imagen, exportar_numerico
from .grafica import generar_grafica
from .malla import generar_malla
from .metricas import calcular_metricas

__all__ = [
    "calcular_metricas",
    "exportar_imagen",
    "exportar_numerico",
    "generar_grafica",
    "generar_malla",
]
