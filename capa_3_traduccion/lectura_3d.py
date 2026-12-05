"""Lectura de volúmenes NIfTI-1 desde bytes para la capa de Traducción."""

from hashlib import sha256
from math import prod
from typing import BinaryIO

import nibabel as nib
import numpy as np
from nibabel.orientations import apply_orientation
from nibabel.spatialimages import HeaderDataError
from numpy.typing import NDArray

from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import DecodedData

from .contenido_nifti import abrir_contenido_nifti
from .escala_nifti import aplicar_escala
from .geometria_nifti import obtener_geometria_nifti


def _leer_intensidades(
    flujo: BinaryIO,
    cabecera: nib.Nifti1Header,
    cantidad_voxeles: int,
    limites: DataReadLimits,
) -> NDArray[np.generic]:
    """Comprueba el presupuesto y lee las intensidades con la escala del archivo."""
    bytes_por_valor = int(cabecera["bitpix"]) // 8
    pendiente, desplazamiento = cabecera.get_slope_inter()  # type: ignore[no-untyped-call]

    # Al aplicar una escala, los valores decodificados pueden ocupar más memoria.
    requiere_escala = pendiente is not None and (pendiente != 1.0 or desplazamiento != 0.0)
    if requiere_escala:
        bytes_por_valor = max(bytes_por_valor, np.dtype(np.float64).itemsize)

    if cantidad_voxeles * bytes_por_valor > limites.max_decompressed_bytes:
        raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)

    # Leemos sin escalado para comprobar si la transformación conserva precisión.
    crudos = np.asarray(cabecera.raw_data_from_fileobj(flujo))  # type: ignore[no-untyped-call]
    if requiere_escala:
        return aplicar_escala(crudos, float(pendiente), float(desplazamiento))
    return crudos


def leer_nifti_3d(
    content: bytes,
    *,
    limits: DataReadLimits,
    atol_mm: float,
) -> DecodedData:
    """Devuelve las intensidades en orientación RAS+, la geometría y la huella del archivo."""
    try:
        with abrir_contenido_nifti(content, limits=limits) as (flujo, cabecera):
            geometria, orientacion = obtener_geometria_nifti(
                cabecera,
                atol_mm=atol_mm,
            )

            # La geometría ya comprobó que la forma tiene tres ejes positivos.
            cantidad_voxeles = prod(geometria.original_shape)
            originales = _leer_intensidades(flujo, cabecera, cantidad_voxeles, limits)

            # Reordenamos los ejes con la misma orientación usada para la geometría.
            trabajo = apply_orientation(originales, orientacion)  # type: ignore[no-untyped-call]

            return DecodedData(
                geometry=geometria,
                intensities=np.asarray(trabajo),
                source_digest=sha256(content).hexdigest(),
            )
    except DataReadError:
        raise
    except (HeaderDataError, OSError, EOFError, ValueError, OverflowError) as error:
        raise DataReadError(DataReadCode.INVALID_IMAGE) from error
