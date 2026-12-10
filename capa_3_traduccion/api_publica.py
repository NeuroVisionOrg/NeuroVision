"""Operaciones de Traducción disponibles para la capa de Control.

leer_datos admite imágenes 2D y volúmenes NIfTI 3D.
previsualizar prepara la vista a partir de las intensidades decodificadas.
preparar_roi, construir_sistema y reconstruir implementan el flujo 2D actual.
"""

from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import DecodedData
from contratos.geometria import InputMode

from .construccion import construir_sistema
from .lectura_2d import leer_datos as leer_imagen_2d
from .lectura_3d import leer_nifti_3d
from .preparacion_roi import preparar_roi
from .previsualizacion import previsualizar
from .reconstruccion import reconstruir
from .referencias import preparar_referencia

__all__ = [
    "construir_sistema",
    "leer_datos",
    "preparar_referencia",
    "preparar_roi",
    "previsualizar",
    "reconstruir",
]

# Tolerancia usada en las pruebas con volúmenes sintéticos, en milímetros.
_ATOL_GEOMETRIA_MM = 1e-5


def leer_datos(content: bytes, mode: InputMode, *, limits: DataReadLimits) -> DecodedData:
    """Selecciona el lector según el modo y devuelve intensidades, geometría e identidad."""
    if mode is InputMode.TWO_D:
        return leer_imagen_2d(content, mode, limits=limits)

    if mode is InputMode.THREE_D:
        return leer_nifti_3d(content, limits=limits, atol_mm=_ATOL_GEOMETRIA_MM)

    raise DataReadError(DataReadCode.UNSUPPORTED_FORMAT)
