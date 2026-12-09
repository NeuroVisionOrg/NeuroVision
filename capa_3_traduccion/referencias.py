"""Preparacion de referencias alineadas exclusivamente para evaluacion."""

from itertools import product
from math import prod
from typing import cast

import numpy as np
from numpy.typing import NDArray

from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import (
    AlignedReference,
    ReferencePolicy,
    validar_politica_referencia,
)
from contratos.fallos_segmentacion import InvalidReferenceError
from contratos.geometria import InputGeometry, InputMode
from contratos.imagen import ROISelection
from contratos.reconstruccion import ROI, forma_roi
from contratos.volumen import ROI3DSelection

from .lectura_2d import leer_png_gris_bytes
from .lectura_3d import leer_nifti_3d

_UMBRAL_BRISC = 128
_ETIQUETA_TUMOR_ITKSNAP = 2
_ETIQUETAS_ITKSNAP = (0, 1, 2)


def _preparar_referencia_2d(
    reference_content: bytes,
    data_geometry: InputGeometry,
    roi: ROISelection,
    *,
    limits: DataReadLimits,
) -> AlignedReference:
    """Valida y recorta una referencia PNG bajo la politica BRISC_BIN_128."""
    if data_geometry.mode is not InputMode.TWO_D:
        raise InvalidReferenceError("La geometria debe ser 2D.")

    # Validar que la ROI pertenece al dominio de la imagen original.
    try:
        shape = forma_roi(data_geometry, roi)
    except ValueError as error:
        raise InvalidReferenceError("ROI de referencia invalida.") from error

    # Reutilizar la lectura segura de PNG sin normalizar sus intensidades.
    try:
        reference = leer_png_gris_bytes(
            reference_content,
            limits=limits,
        )
    except DataReadError as error:
        # Mantener el error de recursos para que Control pueda responder 413.
        if error.code is DataReadCode.DECOMPRESSED_LIMIT:
            raise

        raise InvalidReferenceError("Archivo de referencia 2D invalido.") from error

    # La referencia debe conservar las dimensiones de la imagen original.
    if (
        reference.geometry.original_shape != data_geometry.original_shape
        or reference.geometry.work_shape != data_geometry.work_shape
    ):
        raise InvalidReferenceError("Las dimensiones de la referencia no coinciden con la imagen.")

    # Comprobar el presupuesto de la mascara booleana antes de crearla.
    if shape[0] * shape[1] > limits.max_decompressed_bytes:
        raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)

    # Recortar primero y binarizar despues para evitar una copia innecesaria.
    # El lector PNG garantiza intensidades uint8.
    intensidades = cast(NDArray[np.uint8], reference.intensities)

    recorte = intensidades[
        roi.y_min : roi.y_max,
        roi.x_min : roi.x_max,
    ]

    # Politica BRISC: intensidades >= 128 representan primer plano.
    mask = recorte >= _UMBRAL_BRISC

    return AlignedReference(
        geometry=data_geometry,
        roi=roi,
        mask=mask,
        reference_id=reference.source_digest,
        reference_policy=ReferencePolicy.BRISC_BIN_128,
    )


def _validar_geometria_referencia_3d(
    data_geometry: InputGeometry,
    reference_geometry: InputGeometry,
) -> None:
    """Comprueba la correspondencia fisica de las cuadriculas RAS+."""
    original = data_geometry.spatial
    referencia = reference_geometry.spatial

    if original is None or referencia is None:
        raise InvalidReferenceError("La referencia requiere geometria espacial.")

    if data_geometry.work_shape != reference_geometry.work_shape:
        raise InvalidReferenceError("Las dimensiones de trabajo de la referencia no coinciden.")

    tolerancia = original.atol_mm

    if not np.allclose(
        original.h_work,
        referencia.h_work,
        rtol=0,
        atol=tolerancia,
    ):
        raise InvalidReferenceError("La geometria fisica de la referencia no coincide.")

    # Verificar tambien las esquinas para detectar errores acumulados.
    esquinas = np.array(
        [
            (*posicion, 1)
            for posicion in product(*((0, eje - 1) for eje in data_geometry.work_shape))
        ],
        dtype=np.float64,
    )

    if not np.allclose(
        esquinas @ original.h_work.T,
        esquinas @ referencia.h_work.T,
        rtol=0,
        atol=tolerancia,
    ):
        raise InvalidReferenceError("Las cuadriculas no coinciden en el espacio fisico.")


def _preparar_referencia_3d(
    reference_content: bytes,
    data_geometry: InputGeometry,
    roi: ROI3DSelection,
    *,
    limits: DataReadLimits,
) -> AlignedReference:
    """Prepara una referencia NIfTI bajo la politica ITKSNAP_LABEL_2."""
    if data_geometry.mode is not InputMode.THREE_D or data_geometry.spatial is None:
        raise InvalidReferenceError("La geometria debe ser 3D.")

    try:
        shape = forma_roi(data_geometry, roi)
    except ValueError as error:
        raise InvalidReferenceError("ROI de referencia invalida.") from error

    # Leer y orientar el volumen sin normalizar sus etiquetas.
    try:
        reference = leer_nifti_3d(
            reference_content,
            limits=limits,
            atol_mm=data_geometry.spatial.atol_mm,
        )
    except DataReadError as error:
        if error.code is DataReadCode.DECOMPRESSED_LIMIT:
            raise

        raise InvalidReferenceError("Archivo de referencia 3D invalido.") from error

    # Comprobar dimensiones y correspondencia espacial.
    _validar_geometria_referencia_3d(
        data_geometry,
        reference.geometry,
    )

    # Validar las etiquetas del volumen completo.
    # Se realiza por planos para limitar los arreglos temporales.
    for plano in reference.intensities:
        if not np.isin(plano, _ETIQUETAS_ITKSNAP).all():
            raise InvalidReferenceError("La referencia contiene etiquetas no admitidas.")

    # Verificar el presupuesto de la mascara booleana.
    if prod(shape) > limits.max_decompressed_bytes:
        raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)

    # Recortar usando coordenadas globales de trabajo RAS+.
    recorte = reference.intensities[
        roi.i_min : roi.i_max,
        roi.j_min : roi.j_max,
        roi.k_min : roi.k_max,
    ]

    # Solo la etiqueta 2 representa tumor activo.
    mask = recorte == _ETIQUETA_TUMOR_ITKSNAP

    return AlignedReference(
        geometry=data_geometry,
        roi=roi,
        mask=mask,
        reference_id=reference.source_digest,
        reference_policy=ReferencePolicy.ITKSNAP_LABEL_2,
    )


def preparar_referencia(
    reference_content: bytes,
    data_geometry: InputGeometry,
    roi: ROI,
    reference_policy: ReferencePolicy,
    *,
    limits: DataReadLimits,
) -> AlignedReference:
    """Prepara una referencia alineada exclusivamente para evaluacion."""
    # Verificar que la politica sea compatible con el modo original.
    try:
        validar_politica_referencia(
            data_geometry.mode,
            reference_policy,
        )
    except ValueError as error:
        raise InvalidReferenceError("Politica de referencia incompatible con el modo.") from error

    # Seleccionar el proveedor correspondiente.
    if reference_policy is ReferencePolicy.BRISC_BIN_128 and isinstance(roi, ROISelection):
        return _preparar_referencia_2d(
            reference_content,
            data_geometry,
            roi,
            limits=limits,
        )

    if reference_policy is ReferencePolicy.ITKSNAP_LABEL_2 and isinstance(roi, ROI3DSelection):
        return _preparar_referencia_3d(
            reference_content,
            data_geometry,
            roi,
            limits=limits,
        )

    raise InvalidReferenceError("La ROI es incompatible con la politica de referencia.")
