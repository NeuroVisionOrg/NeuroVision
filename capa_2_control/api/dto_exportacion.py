"""Entradas v2 de exportacion: proyeccion de un snapshot coherente."""

from math import prod
from typing import Literal

import numpy as np

from capa_2_control.api.dto_diagnostico import SolverDiagnosticDTO
from capa_2_control.api.dto_entrada import ROI2DDTO, Coordinate, RequestDTO, Seed2DDTO, Seed3DDTO
from capa_2_control.api.dto_evaluacion import MetricsDTO
from capa_2_control.api.dto_snapshot import RunSnapshotDTO, SnapshotValidado, validar_snapshot
from capa_2_control.casos_uso.ejecucion_segmentacion import ReconstructionStatus
from capa_2_control.casos_uso.exportacion import SolicitudExportacionImagen
from capa_2_control.recursos import ResourceLimits
from contratos.exportacion import NumericDiagnostic, NumericExportData
from contratos.fallos_segmentacion import InvalidResultError
from contratos.imagen import SeedSelection
from contratos.reconstruccion import NormalizationRecord, forma_roi
from contratos.resultados import SolverStatus
from contratos.seleccion import Selection
from contratos.servicios import MetricsResult
from contratos.volumen import Seed3DSelection


def _seleccion(snapshot: RunSnapshotDTO) -> Selection:
    if isinstance(snapshot.roi, ROI2DDTO):
        return snapshot.roi.a_dominio(), SeedSelection(
            tuple(seed.a_dominio() for seed in snapshot.seeds if isinstance(seed, Seed2DDTO))
        )
    return snapshot.roi.a_dominio(), Seed3DSelection(
        tuple(seed.a_dominio() for seed in snapshot.seeds if isinstance(seed, Seed3DDTO))
    )


def _diagnostico(solver: SolverDiagnosticDTO) -> NumericDiagnostic:
    return NumericDiagnostic(
        method=solver.method,
        status=solver.status,
        iterations=solver.iterations,
        sweeps=solver.sweeps,
        initial_residual=solver.initial_residual,
        final_residual=solver.final_residual,
        residual_history=solver.residual_history,
        elapsed_seconds=solver.elapsed_seconds,
        omega_used=solver.omega_used,
        rtol=solver.rtol,
        atol=solver.atol,
        max_iterations=solver.max_iterations,
        stopping_threshold=solver.stopping_threshold,
        initialization=solver.initialization,
        failure_code=solver.failure_code,
        failed_at_sweep=solver.failed_at_sweep,
    )


def _metricas(verified: SnapshotValidado, dto: MetricsDTO | None) -> MetricsResult | None:
    if dto is None:
        return None
    snapshot = verified.snapshot
    if (
        snapshot.solver.status != SolverStatus.CONVERGED
        or snapshot.reconstruction.status != ReconstructionStatus.OK
        or dto.run_id != snapshot.run_id
        or dto.mode != verified.geometry.mode
    ):
        raise InvalidResultError("metricas incompatibles con la ejecucion")
    metrics = dto.a_dominio()
    _validar_conteos(verified, metrics)
    return metrics


def _validar_conteos(verified: SnapshotValidado, metrics: MetricsResult) -> None:
    snapshot = verified.snapshot
    elements = prod(forma_roi(verified.geometry, snapshot.roi.a_dominio()))
    if metrics.true_positives + metrics.false_positives + metrics.false_negatives > elements:
        raise InvalidResultError("conteos de metricas exceden la ROI")
    if verified.mask is not None:
        if metrics.foreground_count != int(np.count_nonzero(verified.mask)):
            raise InvalidResultError("conteo de metricas incompatible con mascara")
        return
    foreground = sum(seed.label == "foreground" for seed in snapshot.seeds)
    background = len(snapshot.seeds) - foreground
    if not foreground <= metrics.foreground_count <= elements - background:
        raise InvalidResultError("conteo de metricas incompatible con semillas")


class NumericExportRequest(RequestDTO):
    contract_version: Literal["2"]
    export_kind: Literal["numeric_csv"]
    snapshot: RunSnapshotDTO
    metrics: MetricsDTO | None = None

    def a_solicitud(self, *, limits: ResourceLimits, geometry_atol_mm: float) -> NumericExportData:
        verified = validar_snapshot(self.snapshot, limits=limits, geometry_atol_mm=geometry_atol_mm)
        snapshot = verified.snapshot
        metrics = _metricas(verified, self.metrics)
        normalization = snapshot.normalization_record
        return NumericExportData(
            run_id=snapshot.run_id,
            system_id=snapshot.system_id,
            mode=verified.geometry.mode,
            preparation_version=snapshot.preparation_version,
            selection=_seleccion(snapshot),
            model=snapshot.effective_model.a_dominio(),
            normalization=NormalizationRecord(
                normalization.minimum, normalization.maximum, normalization.policy
            ),
            connectivity=snapshot.effective_model.connectivity,
            probability_atol=snapshot.effective_model.probability_atol,
            diagnostic=_diagnostico(snapshot.solver),
            reconstruction_status=snapshot.reconstruction.status.value,
            metrics=metrics,
        )


def parsear_exportacion_numerica_acotada(
    content: bytes, *, limits: ResourceLimits, geometry_atol_mm: float
) -> NumericExportData:
    limits.validar_json(len(content))
    request = NumericExportRequest.model_validate_json(content, strict=True)
    return request.a_solicitud(limits=limits, geometry_atol_mm=geometry_atol_mm)


class ProcessedImageExportRequest(RequestDTO):
    contract_version: Literal["2"]
    export_kind: Literal["processed_png"]
    snapshot: RunSnapshotDTO
    slice_index: Coordinate | None = None

    def a_solicitud(
        self, *, limits: ResourceLimits, geometry_atol_mm: float
    ) -> SolicitudExportacionImagen:
        verified = validar_snapshot(self.snapshot, limits=limits, geometry_atol_mm=geometry_atol_mm)
        if (
            verified.mask is None
            or self.snapshot.solver.status != SolverStatus.CONVERGED
            or self.snapshot.reconstruction.status != ReconstructionStatus.OK
        ):
            raise InvalidResultError("PNG requiere una mascara convergente y valida")
        return SolicitudExportacionImagen(
            run_id=self.snapshot.run_id,
            identity=verified.identidad,
            roi=self.snapshot.roi.a_dominio(),
            mask=verified.mask,
            boundary_mask=verified.boundary_mask,
            slice_index=self.slice_index,
        )


def parsear_exportacion_imagen_acotada(
    content: bytes, *, limits: ResourceLimits, geometry_atol_mm: float
) -> SolicitudExportacionImagen:
    limits.validar_json(len(content))
    request = ProcessedImageExportRequest.model_validate_json(content, strict=True)
    return request.a_solicitud(limits=limits, geometry_atol_mm=geometry_atol_mm)
