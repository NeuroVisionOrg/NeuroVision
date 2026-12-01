"""Orquestacion de previsualizacion, sin decodificar ni normalizar imagenes."""

from hashlib import sha256
from typing import Protocol

import numpy as np

from capa_2_control.recursos import ResourceLimits, validar_datos_decodificados
from contratos.admision import DataReadLimits
from contratos.datos import DecodedData, PreviewData
from contratos.geometria import InputGeometry, InputMode


class PreviewOperations(Protocol):
    """Puerto de Control para las dos operaciones publicas de Traduccion."""

    def leer_datos(
        self, content: bytes, mode: InputMode, *, limits: DataReadLimits
    ) -> DecodedData: ...

    def previsualizar(self, data: DecodedData) -> PreviewData: ...


def misma_geometria(
    left: InputGeometry, right: InputGeometry, *, incluir_tolerancia: bool = True
) -> bool:
    """Compara metadatos exactos; la tolerancia interna no viaja en el DTO."""
    if (left.mode, left.original_shape, left.work_shape, left.source_format) != (
        right.mode,
        right.original_shape,
        right.work_shape,
        right.source_format,
    ):
        return False
    a, b = left.spatial, right.spatial
    if a is None or b is None:
        return a is b
    return (
        a.spacing_mm == b.spacing_mm
        and a.axis_codes == b.axis_codes
        and a.affine_source == b.affine_source
        and (not incluir_tolerancia or a.atol_mm == b.atol_mm)
        and np.array_equal(a.h_original, b.h_original)
        and np.array_equal(a.h_work, b.h_work)
        and np.array_equal(a.t_work_to_original, b.t_work_to_original)
    )


class InputMismatchError(ValueError):
    """La identidad declarada no corresponde a la entrada de la ejecucion."""


def leer_datos_verificados(
    content: bytes,
    mode: InputMode,
    limits: ResourceLimits,
    operations: PreviewOperations,
    *,
    expected_input_id: str | None = None,
) -> DecodedData:
    """Revalida identidad; no sustituye la admision previa del lector."""
    limits.validar_archivo(len(content))
    read_limits = DataReadLimits(
        max_decompressed_bytes=limits.max_decompressed_bytes,
        max_axis_length=limits.max_axis_length,
        max_domain_elements=limits.max_domain_elements,
    )
    digest = sha256(content).hexdigest()
    if expected_input_id is not None and digest != expected_input_id:
        raise InputMismatchError("El archivo no coincide con la entrada previsualizada.")
    data = operations.leer_datos(content, mode, limits=read_limits)
    validar_datos_decodificados(data, limits)
    if data.source_digest != digest or data.geometry.mode != mode:
        raise RuntimeError("Traduccion devolvio una identidad o modo incompatible")
    return data


def previsualizar_datos_verificados(
    data: DecodedData, operations: PreviewOperations
) -> PreviewData:
    """Comprueba que la vista conserva la identidad y la geometria decodificadas."""
    preview = operations.previsualizar(data)
    if preview.input_id != data.source_digest or not misma_geometria(
        preview.geometry, data.geometry
    ):
        raise RuntimeError("Traduccion devolvio una vista de otro dominio")
    return preview


def preparar_previsualizacion(
    content: bytes, mode: InputMode, limits: ResourceLimits, operations: PreviewOperations
) -> PreviewData:
    """Prepara la vista con las mismas comprobaciones de entrada de segmentacion."""
    data = leer_datos_verificados(content, mode, limits, operations)
    return previsualizar_datos_verificados(data, operations)
