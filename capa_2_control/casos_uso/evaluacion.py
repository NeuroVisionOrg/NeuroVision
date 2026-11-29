"""Coordina evaluacion de un resultado existente, sin ejecutar SOR."""

from dataclasses import dataclass
from enum import StrEnum
from hashlib import sha256
from re import fullmatch
from typing import Protocol
from uuid import UUID

import numpy as np
from numpy.typing import NDArray

from capa_2_control.casos_uso.previsualizacion import PreviewOperations, misma_geometria
from capa_2_control.casos_uso.revalidacion_resultados import IdentidadResultado, revalidar_origen
from capa_2_control.recursos import ResourceLimits
from contratos.admision import DataReadLimits
from contratos.datos import AlignedReference, ReferencePolicy, validar_politica_referencia
from contratos.fallos_segmentacion import InvalidReferenceError, InvalidResultError
from contratos.geometria import InputGeometry
from contratos.reconstruccion import ROI, forma_roi
from contratos.servicios import MetricsResult


class AssociationEvidence(StrEnum):
    """Tipo de documentacion declarada; no contiene nombres ni datos de pacientes."""

    MANIFEST = "manifest"
    DOCUMENTED_PAIR = "documented_pair"


@dataclass(frozen=True, slots=True, kw_only=True)
class ReferenceAssociation:
    """Confirmacion explicita del operador, no autenticacion de procedencia."""

    input_id: str
    reference_id: str
    evidence: AssociationEvidence
    confirmed: bool
    authorized_use: bool

    def __post_init__(self) -> None:
        if any(
            fullmatch(r"[0-9a-f]{64}", value) is None
            for value in (self.input_id, self.reference_id)
        ):
            raise InvalidReferenceError("identidad de asociacion invalida")
        if not isinstance(self.evidence, AssociationEvidence):
            raise InvalidReferenceError("documentacion de asociacion no admitida")
        if self.confirmed is not True or self.authorized_use is not True:
            raise InvalidReferenceError("se requiere asociacion y uso autorizado confirmados")


@dataclass(frozen=True, slots=True, eq=False, kw_only=True)
class ResultadoEvaluable:
    """Proyeccion de un snapshot validado que contiene una mascara utilizable."""

    run_id: UUID
    identity: IdentidadResultado
    roi: ROI
    mask: NDArray[np.bool_]

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, UUID):
            raise InvalidResultError("identificador de ejecucion invalido")
        try:
            shape = forma_roi(self.identity.geometry, self.roi)
        except ValueError as exc:
            raise InvalidResultError("ROI de resultado invalida") from exc
        if self.mask.dtype != np.dtype("bool") or self.mask.shape != shape:
            raise InvalidResultError("mascara incompatible con la ROI")


@dataclass(frozen=True, slots=True, eq=False, kw_only=True)
class SolicitudEvaluacion:
    result: ResultadoEvaluable
    reference_policy: ReferencePolicy
    association: ReferenceAssociation

    def __post_init__(self) -> None:
        try:
            validar_politica_referencia(self.result.identity.geometry.mode, self.reference_policy)
        except ValueError as exc:
            raise InvalidReferenceError("politica de referencia incompatible con modo") from exc
        if self.association.input_id != self.result.identity.input_id:
            raise InvalidReferenceError("asociacion de otro archivo original")


class ReferenceOperations(PreviewOperations, Protocol):
    """Traduccion valida cuadricula, semantica y recorta sin remuestrear."""

    def preparar_referencia(
        self,
        reference_content: bytes,
        data_geometry: InputGeometry,
        roi: ROI,
        reference_policy: ReferencePolicy,
        *,
        limits: DataReadLimits,
    ) -> AlignedReference: ...


class MetricsOperations(Protocol):
    """Servicios calcula las metricas; Control solo verifica correspondencia."""

    def calcular_metricas(
        self, mask: NDArray[np.bool_], reference: AlignedReference
    ) -> MetricsResult: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class EvaluationOperations:
    translation: ReferenceOperations
    services: MetricsOperations


@dataclass(frozen=True, slots=True)
class ResultadoEvaluacion:
    run_id: UUID
    metrics: MetricsResult


def _validar_referencia(
    reference: object,
    request: SolicitudEvaluacion,
    geometry: InputGeometry,
    limits: ResourceLimits,
) -> None:
    if not isinstance(reference, AlignedReference):
        raise RuntimeError("Traduccion devolvio un contrato de referencia invalido")
    if (
        reference.reference_id != request.association.reference_id
        or reference.reference_policy != request.reference_policy
        or reference.roi != request.result.roi
        or not misma_geometria(reference.geometry, geometry)
        or reference.mask.shape != request.result.mask.shape
        or reference.mask.dtype != np.dtype("bool")
    ):
        raise RuntimeError("Traduccion devolvio una referencia de otro dominio o identidad")
    limits.validar_arreglo(reference.mask.nbytes)
    limits.validar_descompresion(reference.mask.nbytes)


def _validar_metricas(
    metrics: object, reference: AlignedReference, mask: NDArray[np.bool_]
) -> None:
    if not isinstance(metrics, MetricsResult):
        raise RuntimeError("Servicios devolvio un contrato de metricas invalido")
    if (
        metrics.mode != reference.geometry.mode
        or metrics.reference_id != reference.reference_id
        or metrics.reference_policy != reference.reference_policy
        or metrics.domain != "roi"
    ):
        raise RuntimeError("Servicios devolvio metricas de otra referencia o dominio")
    # Validacion de conteos marginales y cota de union; no recalcula TP, Dice ni IoU.
    if (
        metrics.foreground_count != int(np.count_nonzero(mask))
        or metrics.reference_count != int(np.count_nonzero(reference.mask))
        or metrics.true_positives + metrics.false_positives + metrics.false_negatives > mask.size
    ):
        raise RuntimeError("Servicios devolvio conteos incompatibles con los arreglos")


def evaluar_resultado(
    image_content: bytes,
    reference_content: bytes,
    request: SolicitudEvaluacion,
    limits: ResourceLimits,
    operations: EvaluationOperations,
) -> ResultadoEvaluacion:
    """Acepta una ejecucion previa; la referencia jamas alimenta la segmentacion."""
    limits.validar_archivo(len(image_content))
    limits.validar_archivo(len(reference_content))
    limits.validar_arreglo(request.result.mask.nbytes)
    digest = sha256(reference_content).hexdigest()
    if not reference_content or digest != request.association.reference_id:
        raise InvalidReferenceError("el archivo de referencia no coincide con la asociacion")
    origin = revalidar_origen(
        image_content, request.result.identity, limits, operations.translation
    )
    reference = operations.translation.preparar_referencia(
        reference_content,
        origin.data.geometry,
        request.result.roi,
        request.reference_policy,
        limits=DataReadLimits(
            max_decompressed_bytes=limits.max_decompressed_bytes,
            max_axis_length=limits.max_axis_length,
            max_domain_elements=limits.max_domain_elements,
        ),
    )
    _validar_referencia(reference, request, origin.data.geometry, limits)
    metrics = operations.services.calcular_metricas(request.result.mask, reference)
    _validar_metricas(metrics, reference, request.result.mask)
    return ResultadoEvaluacion(request.result.run_id, metrics)
