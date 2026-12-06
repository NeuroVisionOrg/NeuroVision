"""Obtiene la geometría de un volumen NIfTI-1 para trabajar en orientación RAS+."""

from itertools import product

import nibabel as nib
import numpy as np
from nibabel.orientations import inv_ornt_aff, io_orientation
from nibabel.spatialimages import HeaderDataError
from numpy.typing import NDArray

from contratos.admision import DataReadCode, DataReadError
from contratos.geometria import InputGeometry, InputMode, SpatialGeometry

_DIMENSIONES_ESPACIALES = 3


def _seleccionar_afin(
    cabecera: nib.Nifti1Header,
    forma: tuple[int, ...],
    atol_mm: float,
) -> tuple[NDArray[np.float64], str]:
    """Elige la afín declarada y comprueba su coherencia si hay dos disponibles."""
    sform, codigo_s = cabecera.get_sform(coded=True)  # type: ignore[no-untyped-call]
    qform, codigo_q = cabecera.get_qform(coded=True)  # type: ignore[no-untyped-call]

    if codigo_s and codigo_q:
        # Comprobamos que las dos afines sitúen las esquinas en el mismo lugar.
        esquinas = np.array(
            [
                (i, j, k, 1)
                for i, j, k in product(
                    (0, forma[0] - 1),
                    (0, forma[1] - 1),
                    (0, forma[2] - 1),
                )
            ],
            dtype=np.float64,
        )
        if not np.allclose(sform, qform, rtol=0, atol=atol_mm):
            raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)
        if not np.allclose(esquinas @ sform.T, esquinas @ qform.T, rtol=0, atol=atol_mm):
            raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)

    if codigo_s:
        return np.asarray(sform, dtype=np.float64), "sform"
    if codigo_q:
        return np.asarray(qform, dtype=np.float64), "qform"

    raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)


def obtener_geometria_nifti(
    cabecera: nib.Nifti1Header,
    *,
    atol_mm: float,
) -> tuple[InputGeometry, NDArray[np.float64]]:
    """Obtiene la geometría y la orientación que se aplicará a los vóxeles."""
    forma_declarada = cabecera.get_data_shape()  # type: ignore[no-untyped-call]
    forma = tuple(int(eje) for eje in forma_declarada)

    try:
        unidades = cabecera.get_xyzt_units()  # type: ignore[no-untyped-call]
        if len(forma) != _DIMENSIONES_ESPACIALES or unidades[0] != "mm":
            raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)
        if not np.isfinite(atol_mm) or atol_mm < 0:
            raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)

        original, fuente = _seleccionar_afin(cabecera, forma, atol_mm)
        if not np.isfinite(original).all():
            raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)

        # Identificamos qué ejes deben cambiar de orden o de sentido.
        orientacion_original = io_orientation(original)  # type: ignore[no-untyped-call]
        orientacion = np.asarray(orientacion_original, dtype=np.float64)
        if not np.isfinite(orientacion).all():
            raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY)

        # Esta transformación lleva un índice de trabajo a su índice original.
        inversa = inv_ornt_aff(orientacion, forma)  # type: ignore[no-untyped-call]
        transformacion = np.asarray(inversa, dtype=np.int64)
        afin_trabajo = original @ transformacion

        orden = np.argsort(orientacion[:, 0])
        forma_trabajo = tuple(forma[int(eje)] for eje in orden)
        pasos = np.linalg.norm(afin_trabajo[:3, :3], axis=0)

        espacial = SpatialGeometry(
            h_original=original,
            h_work=afin_trabajo,
            t_work_to_original=transformacion,
            spacing_mm=(float(pasos[0]), float(pasos[1]), float(pasos[2])),
            axis_codes=("R", "A", "S"),
            affine_source=fuente,
            atol_mm=atol_mm,
        )
        geometria = InputGeometry(
            mode=InputMode.THREE_D,
            original_shape=forma,
            work_shape=forma_trabajo,
            source_format="NIfTI",
            spatial=espacial,
        )
    except DataReadError:
        raise
    except (HeaderDataError, ValueError, KeyError, np.linalg.LinAlgError) as error:
        raise DataReadError(DataReadCode.UNSUPPORTED_GEOMETRY) from error

    return geometria, orientacion
