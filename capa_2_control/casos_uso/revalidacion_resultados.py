"""Revalida el origen de resultados sin persistencia ni ejecucion numerica."""

from dataclasses import dataclass

from capa_2_control.casos_uso.previsualizacion import (
    InputMismatchError,
    PreviewOperations,
    leer_datos_verificados,
    misma_geometria,
    previsualizar_datos_verificados,
)
from capa_2_control.recursos import ResourceLimits
from contratos.datos import DecodedData, PreviewData
from contratos.geometria import InputGeometry


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class IdentidadResultado:
    """Identidad declarada de una ejecucion, independiente de HTTP."""

    input_id: str
    preparation_version: str
    geometry: InputGeometry


@dataclass(frozen=True, slots=True, eq=False)
class OrigenRevalidado:
    """Datos y vista del archivo cotejado; no certifica la mascara reenviada."""

    data: DecodedData
    preview: PreviewData


def revalidar_origen(
    content: bytes,
    identity: IdentidadResultado,
    limits: ResourceLimits,
    translation: PreviewOperations,
) -> OrigenRevalidado:
    """Coteja hash, geometria y version usando exclusivamente Traduccion."""
    limits.validar_archivo(len(content))
    limits.validar_forma(identity.geometry.original_shape)
    limits.validar_forma(identity.geometry.work_shape)
    data = leer_datos_verificados(
        content,
        identity.geometry.mode,
        limits,
        translation,
        expected_input_id=identity.input_id,
    )
    if not misma_geometria(data.geometry, identity.geometry, incluir_tolerancia=False):
        raise InputMismatchError("La geometria real no coincide con la ejecucion reenviada.")
    preview = previsualizar_datos_verificados(data, translation)
    if preview.preparation_version != identity.preparation_version:
        raise InputMismatchError("La version de preparacion no coincide con la ejecucion.")
    return OrigenRevalidado(data, preview)
