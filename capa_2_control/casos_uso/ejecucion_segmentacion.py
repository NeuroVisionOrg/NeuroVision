"""Coordina un flujo 2D/3D sin implementar traduccion, SOR ni servicios."""

from dataclasses import dataclass, replace
from enum import StrEnum
from math import isfinite
from uuid import UUID, uuid4

from capa_2_control.casos_uso.operaciones_segmentacion import (
    NumericalOperations,
    ServiceOperations,
    TranslationOperations,
)
from capa_2_control.casos_uso.preparacion_segmentacion import (
    EjecucionPreparada,
    SolicitudSegmentacion,
    preparar_ejecucion,
)
from capa_2_control.recursos import ResourceLimits
from contratos.fallos_segmentacion import GraphError, MeshError, ReconstructionError
from contratos.geometria import InputGeometry, InputMode
from contratos.reconstruccion import NormalizationRecord, calcular_digest_sistema
from contratos.resultados import SolverResult
from contratos.segmentacion import (
    SegmentationResult,
    VolumeSegmentationResult,
    validar_reconstruccion,
)
from contratos.servicios import ExportResult, MeshResult, MeshStatus


class ReconstructionStatus(StrEnum):
    OK = "OK"
    NOT_RUN = "NOT_RUN"
    FAILED = "FAILED"


class MeshExecutionStatus(StrEnum):
    OK = "OK"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"
    FAILED = "FAILED"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_RUN = "NOT_RUN"


class GraphStatus(StrEnum):
    OK = "OK"
    UNAVAILABLE = "UNAVAILABLE"
    FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class OperacionesSegmentacion:
    """Puertos inyectados desde la composicion, nunca desde capas hermanas."""

    translation: TranslationOperations
    numerical: NumericalOperations
    services: ServiceOperations


@dataclass(frozen=True, slots=True, kw_only=True, eq=False)
class ResultadoEjecucion:
    """Resultado interno por etapas; sin matriz CSR ni serializacion HTTP."""

    run_id: UUID
    solicitud: SolicitudSegmentacion
    system_id: str
    geometry: InputGeometry
    normalization_record: NormalizationRecord
    probability_atol: float
    solver: SolverResult
    reconstruction: SegmentationResult | VolumeSegmentationResult | None
    mesh: MeshResult | None
    graph_status: GraphStatus
    graph: ExportResult | None
    preview_warnings: tuple[str, ...]

    @property
    def reconstruction_status(self) -> ReconstructionStatus:
        if not self.solver.converged:
            return ReconstructionStatus.NOT_RUN
        if self.reconstruction is None:
            return ReconstructionStatus.FAILED
        return ReconstructionStatus.OK

    @property
    def mesh_status(self) -> MeshExecutionStatus:
        if self.solicitud.mode == InputMode.TWO_D:
            return MeshExecutionStatus.NOT_APPLICABLE
        if self.mesh is None:
            return MeshExecutionStatus.NOT_RUN
        return MeshExecutionStatus(self.mesh.status.value)

    @property
    def error_codes(self) -> tuple[str, ...]:
        codes: list[str] = []
        if not self.solver.converged:
            codes.append(self.solver.status.value)
        if self.reconstruction_status == ReconstructionStatus.FAILED:
            codes.append("RECONSTRUCTION_FAILED")
        if self.mesh_status in {MeshExecutionStatus.UNAVAILABLE, MeshExecutionStatus.FAILED}:
            codes.append(f"MESH_{self.mesh_status.value}")
        if self.graph_status == GraphStatus.FAILED:
            codes.append("GRAPH_FAILED")
        return tuple(codes)


def _validar_tolerancia(solicitud: SolicitudSegmentacion, probability_atol: float) -> None:
    threshold = solicitud.model.threshold
    if (
        isinstance(probability_atol, bool)
        or not isfinite(probability_atol)
        or not 0 <= probability_atol < min(threshold, 1 - threshold)
    ):
        raise ValueError("Tolerancia interna de reconstruccion invalida")


def _resolver(prepared: EjecucionPreparada, numerical: NumericalOperations) -> SolverResult:
    system = prepared.build.system
    config = prepared.solicitud.solver
    result = numerical.resolver_sor(system, config)
    if calcular_digest_sistema(system) != prepared.build.system_digest:
        raise RuntimeError("Metodos modifico el sistema aceptado")
    actual = (result.method, result.omega_used, result.rtol, result.atol, result.max_iterations)
    expected = (config.method, config.omega, config.rtol, config.atol, config.max_iterations)
    if actual != expected or result.initialization != "zero":
        raise RuntimeError("Metodos devolvio una configuracion distinta de la solicitada")
    try:
        result.validar_para_sistema(system)
    except ValueError as error:
        raise RuntimeError("Solucion incompatible con el sistema aceptado") from error
    # Protege la solucion frente a modificaciones accidentales aguas abajo.
    if result.solution is not None:
        solution = result.solution.copy()
        solution.setflags(write=False)
        result = replace(result, solution=solution)
    return result


def _reconstruir(
    prepared: EjecucionPreparada,
    result: SolverResult,
    translation: TranslationOperations,
    probability_atol: float,
) -> SegmentationResult | VolumeSegmentationResult | None:
    if not result.converged:
        return None
    try:
        reconstruction = translation.reconstruir(prepared.build.context, result)
    except ReconstructionError:
        return None
    return _revalidar_reconstruccion(prepared, result, reconstruction, probability_atol)


def _revalidar_reconstruccion(
    prepared: EjecucionPreparada,
    result: SolverResult,
    reconstruction: SegmentationResult | VolumeSegmentationResult,
    probability_atol: float,
) -> SegmentationResult | VolumeSegmentationResult | None:
    """Comprueba estructura y correspondencia con el contexto aceptado."""
    valid_type = (
        isinstance(reconstruction, SegmentationResult)
        if prepared.solicitud.mode == InputMode.TWO_D
        else isinstance(reconstruction, VolumeSegmentationResult)
    )
    if not valid_type:
        return None
    if reconstruction.solver_result is not result:
        return None
    try:
        # Los arreglos de los contratos son mutables: revalidar antes de publicar.
        reconstruction = replace(reconstruction)
        validar_reconstruccion(prepared.build.context, reconstruction, probability_atol)
    except ValueError:
        # Fallo interno de reconstruccion: conservar diagnostico, nunca la mascara.
        return None
    return reconstruction


type _ContenidoArreglo = tuple[tuple[int, ...], str, bytes]


def _contenido_reconstruccion(
    reconstruction: VolumeSegmentationResult,
) -> tuple[_ContenidoArreglo, ...]:
    """Captura forma, dtype y contenido exacto en orden C."""
    return tuple(
        (array.shape, array.dtype.str, array.tobytes(order="C"))
        for array in (reconstruction.probability_map, reconstruction.mask)
    )


def _malla(
    reconstruction: SegmentationResult | VolumeSegmentationResult | None,
    services: ServiceOperations,
) -> MeshResult | None:
    if not isinstance(reconstruction, VolumeSegmentationResult):
        return None
    try:
        mesh = services.generar_malla(reconstruction)
    except MeshError:
        return MeshResult(MeshStatus.FAILED, reason="MESH_FAILED")
    if mesh.mesh is not None and mesh.mesh.touches_boundary != reconstruction.touches_boundary:
        return MeshResult(MeshStatus.FAILED, reason="MESH_BOUNDARY_MISMATCH")
    return mesh


def _grafica(
    result: SolverResult, services: ServiceOperations
) -> tuple[GraphStatus, ExportResult | None]:
    try:
        graph = services.generar_grafica(result)
    except GraphError:
        return GraphStatus.FAILED, None
    if graph is None:
        return GraphStatus.UNAVAILABLE, None
    if graph.media_type != "image/png" or not graph.content.startswith(b"\x89PNG\r\n\x1a\n"):
        return GraphStatus.FAILED, None
    return GraphStatus.OK, graph


def ejecutar_segmentacion(
    content: bytes,
    solicitud: SolicitudSegmentacion,
    limits: ResourceLimits,
    operaciones: OperacionesSegmentacion,
    *,
    probability_atol: float,
) -> ResultadoEjecucion:
    """Ejecuta una solicitud aceptada; los rechazos previos conservan sus tipos.

    Los fallos previstos de salidas secundarias no eliminan el diagnostico ni
    la mascara valida. Los errores inesperados no se convierten en exito.
    """
    _validar_tolerancia(solicitud, probability_atol)
    prepared = preparar_ejecucion(content, solicitud, limits, operaciones.translation)
    result = _resolver(prepared, operaciones.numerical)
    reconstruction = _reconstruir(prepared, result, operaciones.translation, probability_atol)
    contenido = (
        _contenido_reconstruccion(reconstruction)
        if isinstance(reconstruction, VolumeSegmentationResult)
        else None
    )
    mesh = _malla(reconstruction, operaciones.services)
    if (
        isinstance(reconstruction, VolumeSegmentationResult)
        and _contenido_reconstruccion(reconstruction) != contenido
    ):
        reconstruction = None
        mesh = None

    graph_status, graph = _grafica(result, operaciones.services)
    if isinstance(reconstruction, VolumeSegmentationResult):
        if _contenido_reconstruccion(reconstruction) != contenido:
            reconstruction = None
        else:
            reconstruction = _revalidar_reconstruccion(
                prepared, result, reconstruction, probability_atol
            )
        if reconstruction is None:
            # Una reconstruccion alterada invalida tambien su superficie.
            mesh = None
    return ResultadoEjecucion(
        run_id=uuid4(),
        solicitud=solicitud,
        system_id=prepared.build.system_digest,
        geometry=prepared.build.context.geometry,
        normalization_record=prepared.build.context.normalization_record,
        probability_atol=probability_atol,
        solver=result,
        reconstruction=reconstruction,
        mesh=mesh,
        graph_status=graph_status,
        graph=graph,
        preview_warnings=prepared.preview_warnings,
    )
