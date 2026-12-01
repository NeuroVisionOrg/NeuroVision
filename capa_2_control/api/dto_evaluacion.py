"""Entrada y salida de evaluacion v2, sin calcular metricas ni resolver sistemas."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from capa_2_control.api.dto_diagnostico import NonNegativeInt
from capa_2_control.api.dto_entrada import InputId, NonNegativeFloat, RequestDTO
from capa_2_control.api.dto_snapshot import RunSnapshotDTO, validar_snapshot
from capa_2_control.casos_uso.ejecucion_segmentacion import ReconstructionStatus
from capa_2_control.casos_uso.evaluacion import (
    AssociationEvidence,
    ReferenceAssociation,
    ResultadoEvaluable,
    ResultadoEvaluacion,
    SolicitudEvaluacion,
)
from capa_2_control.recursos import ResourceLimits
from contratos.datos import ReferencePolicy
from contratos.fallos_segmentacion import InvalidResultError
from contratos.geometria import InputMode
from contratos.resultados import SolverStatus
from contratos.servicios import MetricsResult

type Fraction = Annotated[float, Field(ge=0, le=1, strict=True)]


class ReferenceAssociationDTO(RequestDTO):
    input_id: InputId
    reference_id: InputId
    evidence: AssociationEvidence
    confirmed: bool
    authorized_use: bool

    def a_dominio(self) -> ReferenceAssociation:
        return ReferenceAssociation(
            input_id=self.input_id,
            reference_id=self.reference_id,
            evidence=self.evidence,
            confirmed=self.confirmed,
            authorized_use=self.authorized_use,
        )


class EvaluationRequest(RequestDTO):
    contract_version: Literal["2"]
    snapshot: RunSnapshotDTO
    reference_policy: ReferencePolicy
    association: ReferenceAssociationDTO

    def a_solicitud(
        self, *, limits: ResourceLimits, geometry_atol_mm: float
    ) -> SolicitudEvaluacion:
        association = self.association.a_dominio()
        snapshot = validar_snapshot(self.snapshot, limits=limits, geometry_atol_mm=geometry_atol_mm)
        if (
            snapshot.mask is None
            or self.snapshot.solver.status != SolverStatus.CONVERGED
            or self.snapshot.reconstruction.status != ReconstructionStatus.OK
        ):
            raise InvalidResultError("evaluacion requiere una mascara convergente y valida")
        result = ResultadoEvaluable(
            run_id=self.snapshot.run_id,
            identity=snapshot.identidad,
            roi=self.snapshot.roi.a_dominio(),
            mask=snapshot.mask,
        )
        return SolicitudEvaluacion(
            result=result, reference_policy=self.reference_policy, association=association
        )


def parsear_evaluacion_acotada(
    content: bytes, *, limits: ResourceLimits, geometry_atol_mm: float
) -> SolicitudEvaluacion:
    limits.validar_json(len(content))
    request = EvaluationRequest.model_validate_json(content, strict=True)
    return request.a_solicitud(limits=limits, geometry_atol_mm=geometry_atol_mm)


class MetricsDTO(RequestDTO):
    """Metricas de una ejecucion y una referencia, solo dentro de la ROI."""

    contract_version: Literal["2"] = "2"
    run_id: UUID
    mode: InputMode
    reference_id: InputId
    reference_policy: ReferencePolicy
    domain: Literal["roi"] = "roi"
    foreground_count: NonNegativeInt
    reference_count: NonNegativeInt
    true_positives: NonNegativeInt
    false_positives: NonNegativeInt
    false_negatives: NonNegativeInt
    dice: Fraction | None
    iou: Fraction | None
    volume_mm3: NonNegativeFloat | None = None

    def a_dominio(self) -> MetricsResult:
        return MetricsResult(
            mode=self.mode,
            reference_id=self.reference_id,
            reference_policy=self.reference_policy,
            foreground_count=self.foreground_count,
            reference_count=self.reference_count,
            true_positives=self.true_positives,
            false_positives=self.false_positives,
            false_negatives=self.false_negatives,
            dice=self.dice,
            iou=self.iou,
            domain=self.domain,
            volume_mm3=self.volume_mm3,
        )

    @model_validator(mode="after")
    def validar_metricas(self) -> Self:
        self.a_dominio()
        return self


def a_dto_metricas(result: ResultadoEvaluacion) -> MetricsDTO:
    metrics = result.metrics
    return MetricsDTO(
        run_id=result.run_id,
        mode=metrics.mode,
        reference_id=metrics.reference_id,
        reference_policy=metrics.reference_policy,
        foreground_count=metrics.foreground_count,
        reference_count=metrics.reference_count,
        true_positives=metrics.true_positives,
        false_positives=metrics.false_positives,
        false_negatives=metrics.false_negatives,
        dice=metrics.dice,
        iou=metrics.iou,
        volume_mm3=metrics.volume_mm3,
    )


def serializar_metricas_acotadas(result: ResultadoEvaluacion, limits: ResourceLimits) -> bytes:
    content = a_dto_metricas(result).model_dump_json().encode("utf-8")
    limits.validar_respuesta(len(content))
    return content
