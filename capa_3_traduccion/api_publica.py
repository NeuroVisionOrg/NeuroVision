"""Operaciones de Traducción que la capa de Control puede usar en el flujo 2D.

leer_datos lee la imagen recibida en bytes y conserva sus intensidades.
previsualizar prepara la vista en la que el usuario selecciona la región.
preparar_roi recorta esa región, normaliza sus intensidades y ubica las semillas.
construir_sistema genera la matriz A, el vector b y el orden de las incógnitas.
reconstruir coloca la solución en los píxeles y produce la máscara y su contorno.
"""

from .construccion import construir_sistema
from .lectura_2d import leer_datos
from .preparacion_roi import preparar_roi
from .previsualizacion import previsualizar
from .reconstruccion import reconstruir

__all__ = [
    "construir_sistema",
    "leer_datos",
    "preparar_roi",
    "previsualizar",
    "reconstruir",
]
