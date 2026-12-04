"""Superficie de una máscara 3D en el sistema físico RAS+ del volumen."""

import numpy as np
from skimage.measure import marching_cubes

from contratos.segmentacion import VolumeSegmentationResult
from contratos.servicios import MeshData, MeshResult, MeshStatus

_MINIMO_POR_EJE = 2


def generar_malla(result: VolumeSegmentationResult) -> MeshResult:
    """Extrae la superficie dentro del recorte, sin cerrar sus bordes con vóxeles ficticios."""
    mask = result.mask
    if min(mask.shape) < _MINIMO_POR_EJE or not mask.any() or mask.all():
        return MeshResult(
            MeshStatus.UNAVAILABLE, reason="La ROI no contiene un cruce de nivel 0.5."
        )
    espacial = result.geometry.spatial
    if espacial is None:
        return MeshResult(MeshStatus.UNAVAILABLE, reason="Falta la geometría física.")
    try:
        # Para un primer plano alto, ascent da caras con normal exterior en orden de mano derecha.
        vertices, caras, _, _ = marching_cubes(  # type: ignore[no-untyped-call]
            mask.astype(np.float32), level=0.5, gradient_direction="ascent", allow_degenerate=False
        )
    except (RuntimeError, ValueError) as error:
        return MeshResult(MeshStatus.FAILED, reason=f"Falló la extracción: {error}")

    afin = espacial.h_work
    globales = vertices.astype(np.float64) + result.roi.origin
    fisicos = globales @ afin[:3, :3].T + afin[:3, 3]
    aviso = ("La superficie alcanza el borde de la ROI.",) if result.touches_boundary else ()
    try:
        malla = MeshData(
            vertices=fisicos,
            faces=caras.astype(np.int64),
            touches_boundary=result.touches_boundary,
            warnings=aviso,
        )
    except ValueError as error:
        return MeshResult(MeshStatus.UNAVAILABLE, reason=str(error))
    estado = MeshStatus.PARTIAL if result.touches_boundary else MeshStatus.OK
    return MeshResult(estado, mesh=malla)
