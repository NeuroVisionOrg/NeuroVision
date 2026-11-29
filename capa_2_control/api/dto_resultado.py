"""Composicion de RunResultDTO v2; no ejecuta ni recalcula segmentacion."""

from typing import Literal, Self
from uuid import UUID

from pydantic import ConfigDict, model_validator

from capa_2_control.api.dto_diagnostico import (
    PositiveFloat,
    SolverDiagnosticDTO,
    a_dto_solver,
)
from capa_2_control.api.dto_entrada import (
    ROI2DDTO,
    ROI3DDTO,
    InputId,
    Label,
    ModelParameters,
    NonNegativeFloat,
    PreparationVersion,
    RequestDTO,
    Seed2DDTO,
    Seed3DDTO,
    SolverParameters,
)
from capa_2_control.api.dto_previsualizacion import (
    FiniteFloat,
    ImageGeometry2D,
    ImageGeometryDTO,
    a_dto_geometria,
)
from capa_2_control.api.dto_reconstruccion import ReconstructionDTO, a_dto_reconstruccion
from capa_2_control.api.dto_servicios import GraphDTO, MeshDTO, a_dto_grafica, a_dto_malla
from capa_2_control.api.errores import DiagnosticMessage
from capa_2_control.casos_uso.ejecucion_segmentacion import (
    GraphStatus,
    MeshExecutionStatus,
    ReconstructionStatus,
    ResultadoEjecucion,
)
from capa_2_control.recursos import ResourceLimits
from capa_2_control.validaciones import validar_seleccion, validar_seleccion_3d_forma
from contratos.imagen import ROISelection, SeedLabel, SeedSelection
from contratos.reconstruccion import NormalizationRecord
from contratos.resultados import SolverStatus
from contratos.solver import SolverMethod
from contratos.volumen import ROI3DSelection, Seed3DSelection

_AVAILABLE_MESH = frozenset({MeshExecutionStatus.OK, MeshExecutionStatus.PARTIAL})


class EffectiveModelDTO(ModelParameters):
    connectivity: Literal[4, 6]
    boundary_policy: Literal["roi_only_v1"]
    weight_policy: Literal["intensity_exponential_v1"]
    normalization_policy: Literal["roi_minmax_v1"]
    probability_atol: NonNegativeFloat

    @model_validator(mode="after")
    def validar_margen(self) -> Self:
        if self.probability_atol >= min(self.threshold, 1 - self.threshold):
            raise ValueError("margen de probabilidades incompatible con umbral")
        return self


class EffectiveSolverDTO(SolverParameters):
    method: SolverMethod
    initialization: Literal["zero"]
    stopping_threshold: PositiveFloat


class NormalizationRecordDTO(RequestDTO):
    minimum: FiniteFloat
    maximum: FiniteFloat
    policy: Literal["roi_minmax_v1"]
    constant_intensity: bool

    @model_validator(mode="after")
    def validar_registro(self) -> Self:
        record = NormalizationRecord(self.minimum, self.maximum, self.policy)
        if record.constant_intensity != self.constant_intensity:
            raise ValueError("registro de intensidad constante incoherente")
        return self


type SelectionDTO = tuple[ROI2DDTO | ROI3DDTO, tuple[Seed2DDTO | Seed3DDTO, ...]]


class RunCoreDTO(RequestDTO):
    """Campos comunes de identidad, geometria y diagnostico v2."""

    model_config = ConfigDict(serialize_by_alias=True)

    contract_version: Literal["2"]
    request_id: UUID
    run_id: UUID
    input_id: InputId
    preparation_version: PreparationVersion
    system_id: InputId
    geometry: ImageGeometryDTO
    roi: ROI2DDTO | ROI3DDTO
    seeds: tuple[Seed2DDTO | Seed3DDTO, ...]
    effective_model: EffectiveModelDTO
    effective_solver: EffectiveSolverDTO
    normalization_record: NormalizationRecordDTO
    solver: SolverDiagnosticDTO

    def _validar_seleccion(self) -> tuple[int, ...]:
        roi = self.roi.a_dominio()
        if isinstance(self.geometry, ImageGeometry2D):
            seeds_2d = tuple(s.a_dominio() for s in self.seeds if isinstance(s, Seed2DDTO))
            if not isinstance(roi, ROISelection) or len(seeds_2d) != len(self.seeds):
                raise ValueError("seleccion incompatible con modo 2D")
            height, width = self.geometry.work_shape
            validar_seleccion(width, height, roi, SeedSelection(seeds_2d))
            return roi.height, roi.width
        seeds_3d = tuple(s.a_dominio() for s in self.seeds if isinstance(s, Seed3DDTO))
        if not isinstance(roi, ROI3DSelection) or len(seeds_3d) != len(self.seeds):
            raise ValueError("seleccion incompatible con modo 3D")
        validar_seleccion_3d_forma(self.geometry.work_shape, roi, Seed3DSelection(seeds_3d))
        return roi.shape

    def _validar_configuracion(self) -> None:
        connectivity = 4 if isinstance(self.geometry, ImageGeometry2D) else 6
        if self.effective_model.connectivity != connectivity:
            raise ValueError("conectividad incompatible con modo")
        config, solver = self.effective_solver, self.solver
        expected = (
            config.method,
            config.omega,
            config.rtol,
            config.atol,
            config.max_iterations,
            config.initialization,
            config.stopping_threshold,
        )
        actual = (
            solver.method,
            solver.omega_used,
            solver.rtol,
            solver.atol,
            solver.max_iterations,
            solver.initialization,
            solver.stopping_threshold,
        )
        if expected != actual:
            raise ValueError("configuracion efectiva incompatible con diagnostico")

    def _validar_reconstruccion(
        self, reconstruction: ReconstructionDTO, shape: tuple[int, ...]
    ) -> None:
        converged = self.solver.status == SolverStatus.CONVERGED
        if converged != (reconstruction.status != ReconstructionStatus.NOT_RUN):
            raise ValueError("estado de reconstruccion incompatible con SOR")
        if reconstruction.mask is not None and reconstruction.mask.shape != shape:
            raise ValueError("mascara incompatible con forma de ROI")


class RunResultDTO(RunCoreDTO):
    """Salida del servidor; no admite snapshots como evidencia autentica."""

    model_config = ConfigDict(serialize_by_alias=True)

    reconstruction: ReconstructionDTO
    mesh: MeshDTO
    graph: GraphDTO
    errors: tuple[DiagnosticMessage, ...]
    warnings: tuple[DiagnosticMessage, ...]

    @model_validator(mode="after")
    def validar_composicion(self) -> Self:
        shape = self._validar_seleccion()
        self._validar_configuracion()
        self._validar_etapas(shape)
        if any(m.request_id != self.request_id for m in (*self.errors, *self.warnings)):
            raise ValueError("mensaje asociado a otra solicitud")
        return self

    def _validar_etapas(self, shape: tuple[int, ...]) -> None:
        self._validar_reconstruccion(self.reconstruction, shape)
        self._validar_estado_malla()

    def _validar_estado_malla(self) -> None:
        status = self.mesh.status
        if isinstance(self.geometry, ImageGeometry2D):
            allowed = {MeshExecutionStatus.NOT_APPLICABLE}
        elif self.reconstruction.status != ReconstructionStatus.OK:
            allowed = {MeshExecutionStatus.NOT_RUN}
        else:
            allowed = {
                *_AVAILABLE_MESH,
                MeshExecutionStatus.UNAVAILABLE,
                MeshExecutionStatus.FAILED,
            }
        if status not in allowed:
            raise ValueError("estado de malla incompatible con modo o reconstruccion")
        if status in _AVAILABLE_MESH and (
            self.reconstruction.touches_boundary != (status == MeshExecutionStatus.PARTIAL)
        ):
            raise ValueError("estado de malla incompatible con contacto de frontera")


def _label(label: SeedLabel) -> Label:
    return "foreground" if label == SeedLabel.FOREGROUND else "background"


def _seleccion(result: ResultadoEjecucion) -> SelectionDTO:
    roi, seeds = result.solicitud.selection
    if isinstance(roi, ROISelection) and isinstance(seeds, SeedSelection):
        return (
            ROI2DDTO(x_min=roi.x_min, y_min=roi.y_min, x_max=roi.x_max, y_max=roi.y_max),
            tuple(Seed2DDTO(x=s.x, y=s.y, label=_label(s.label)) for s in seeds.seeds),
        )
    if isinstance(roi, ROI3DSelection) and isinstance(seeds, Seed3DSelection):
        return (
            ROI3DDTO(
                i_min=roi.i_min,
                j_min=roi.j_min,
                k_min=roi.k_min,
                i_max=roi.i_max,
                j_max=roi.j_max,
                k_max=roi.k_max,
            ),
            tuple(Seed3DDTO(i=s.i, j=s.j, k=s.k, label=_label(s.label)) for s in seeds.seeds),
        )
    raise ValueError("seleccion interna incompatible")


def _modelo(result: ResultadoEjecucion) -> EffectiveModelDTO:
    model = result.solicitud.model
    return EffectiveModelDTO.model_validate(
        {
            "beta": model.beta,
            "threshold": model.threshold,
            "connectivity": 4 if isinstance(result.solicitud.selection[0], ROISelection) else 6,
            "boundary_policy": model.boundary_policy,
            "weight_policy": model.weight_policy,
            "normalization_policy": result.normalization_record.policy,
            "probability_atol": result.probability_atol,
        }
    )


def _configuracion(result: ResultadoEjecucion) -> EffectiveSolverDTO:
    config = result.solicitud.solver
    if config.x0 is not None:
        raise ValueError("segmentacion exige inicializacion cero")
    return EffectiveSolverDTO(
        method=config.method,
        omega=config.omega,
        rtol=config.rtol,
        atol=config.atol,
        max_iterations=config.max_iterations,
        initialization="zero",
        stopping_threshold=result.solver.stopping_threshold,
    )


def _normalizacion(record: NormalizationRecord) -> NormalizationRecordDTO:
    return NormalizationRecordDTO.model_validate(
        {
            "minimum": record.minimum,
            "maximum": record.maximum,
            "policy": record.policy,
            "constant_intensity": record.constant_intensity,
        }
    )


# Mensajes publicos controlados: no publicar textos libres de las capas.
_MESSAGES = {
    "MAX_ITERATIONS": "SOR alcanzo el maximo de iteraciones sin converger.",
    "NUMERICAL_FAILURE": "SOR presento un fallo numerico.",
    "RECONSTRUCTION_FAILED": "No se obtuvo una reconstruccion valida.",
    "MESH_UNAVAILABLE": "No se obtuvo una superficie representable.",
    "MESH_FAILED": "No se pudo generar la superficie.",
    "MESH_INVALID_DATA": "La superficie es incompatible con la reconstruccion.",
    "MESH_PRECISION_LIMIT": "La superficie excede la tolerancia de transporte.",
    "MESH_INDEX_LIMIT": "La superficie excede el rango de indices de transporte.",
    "GRAPH_UNAVAILABLE": "La grafica no esta disponible.",
    "GRAPH_FAILED": "No se pudo generar la grafica.",
    "GRAPH_INVALID_FORMAT": "La grafica no tiene el formato admitido.",
    "PAYLOAD_LIMIT": "La salida secundaria excede el presupuesto de bytes.",
    "CONSTANT_INTENSITY": "La ROI tiene intensidad constante.",
    "ROI_BOUNDARY_CONTACT": "La mascara toca la frontera de la ROI.",
    "MESH_PARTIAL": "La superficie es parcial; no representa un volumen completo.",
    "PREVIEW_WARNING": "La previsualizacion informo una advertencia.",
    "RECONSTRUCTION_WARNING": "La reconstruccion informo una advertencia.",
    "MESH_WARNING": "La generacion de superficie informo una advertencia.",
}


def _mensaje(request_id: UUID, stage: str, code: str) -> DiagnosticMessage:
    return DiagnosticMessage(stage=stage, code=code, message=_MESSAGES[code], request_id=request_id)


def _errores(dto: RunResultDTO) -> tuple[DiagnosticMessage, ...]:
    codes: list[tuple[str, str]] = []
    if dto.solver.status != SolverStatus.CONVERGED:
        codes.append(("solver", dto.solver.status.value))
    if dto.reconstruction.status == ReconstructionStatus.FAILED:
        codes.append(("reconstruction", "RECONSTRUCTION_FAILED"))
    if dto.mesh.reason is not None:
        codes.append(("mesh", dto.mesh.reason))
    if dto.graph.status == GraphStatus.FAILED and dto.graph.reason is not None:
        codes.append(("graph", dto.graph.reason))
    return tuple(_mensaje(dto.request_id, stage, code) for stage, code in codes)


def _advertencias(dto: RunResultDTO, preview_warned: bool) -> tuple[DiagnosticMessage, ...]:
    codes: list[tuple[str, str]] = []
    if preview_warned:
        codes.append(("preview", "PREVIEW_WARNING"))
    if dto.normalization_record.constant_intensity:
        codes.append(("normalization", "CONSTANT_INTENSITY"))
    if dto.reconstruction.touches_boundary:
        codes.append(("reconstruction", "ROI_BOUNDARY_CONTACT"))
    if dto.reconstruction.warnings:
        codes.append(("reconstruction", "RECONSTRUCTION_WARNING"))
    if dto.mesh.status == MeshExecutionStatus.PARTIAL:
        codes.append(("mesh", "MESH_PARTIAL"))
    if dto.mesh.warnings:
        codes.append(("mesh", "MESH_WARNING"))
    if dto.graph.status == GraphStatus.UNAVAILABLE and dto.graph.reason is not None:
        codes.append(("graph", dto.graph.reason))
    return tuple(_mensaje(dto.request_id, stage, code) for stage, code in codes)


def _mensajes(dto: RunResultDTO, preview_warned: bool) -> RunResultDTO:
    # Solo actualizaciones de mensajes construidos localmente; no recibe JSON externo.
    return dto.model_copy(
        update={
            "errors": _errores(dto),
            "warnings": _advertencias(dto, preview_warned),
        }
    )


def a_dto_run_result(
    result: ResultadoEjecucion, *, limits: ResourceLimits, mesh_atol_mm: float
) -> RunResultDTO:
    """Composicion tipada; el transporte HTTP debe usar el serializador acotado."""
    solicitud = result.solicitud
    if result.geometry.mode != solicitud.mode or result.geometry.work_shape != solicitud.work_shape:
        raise ValueError("geometria incompatible con solicitud")
    limits.validar_forma(result.geometry.original_shape)
    limits.validar_forma(result.geometry.work_shape)
    limits.validar_iteraciones(result.solver.max_iterations)
    roi, seeds = _seleccion(result)
    domain_roi = roi.a_dominio()
    limits.validar_roi(
        domain_roi.area if isinstance(domain_roi, ROISelection) else domain_roi.volume,
        len(seeds),
    )
    reconstruction = a_dto_reconstruccion(result, limits=limits)
    mesh = a_dto_malla(result, limits=limits, mesh_atol_mm=mesh_atol_mm)
    # No retransmitir advertencias de texto libre ni datos de archivos.
    if reconstruction.warnings:
        reconstruction = reconstruction.model_copy(update={"warnings": ("RECONSTRUCTION_WARNING",)})
    if mesh.warnings:
        mesh = mesh.model_copy(update={"warnings": ("MESH_WARNING",)})
    dto = RunResultDTO(
        contract_version="2",
        request_id=solicitud.request_id,
        run_id=result.run_id,
        input_id=solicitud.input_id,
        preparation_version=solicitud.preparation_version,
        system_id=result.system_id,
        geometry=a_dto_geometria(result.geometry),
        roi=roi,
        seeds=seeds,
        effective_model=_modelo(result),
        effective_solver=_configuracion(result),
        normalization_record=_normalizacion(result.normalization_record),
        solver=a_dto_solver(result.solver),
        reconstruction=reconstruction,
        mesh=mesh,
        graph=a_dto_grafica(result, limits=limits),
        errors=(),
        warnings=(),
    )
    return _mensajes(dto, bool(result.preview_warnings))


def _sin_secundarias(dto: RunResultDTO, *, mesh: bool, graph: bool) -> RunResultDTO:
    """Retira solo salidas disponibles y actualiza sus mensajes de transporte."""
    changes: dict[str, object] = {}
    if mesh and dto.mesh.status in _AVAILABLE_MESH:
        changes["mesh"] = MeshDTO(status=MeshExecutionStatus.UNAVAILABLE, reason="PAYLOAD_LIMIT")
    if graph and dto.graph.status == GraphStatus.OK:
        changes["graph"] = GraphDTO(status=GraphStatus.UNAVAILABLE, reason="PAYLOAD_LIMIT")
    preview_warned = any(w.code == "PREVIEW_WARNING" for w in dto.warnings)
    return _mensajes(dto.model_copy(update=changes), preview_warned)


def serializar_run_result_acotado(
    result: ResultadoEjecucion, limits: ResourceLimits, *, mesh_atol_mm: float
) -> bytes:
    """Mide los bytes UTF-8 exactos; prioriza diagnostico, mascara y grafica.

    Intenta respuesta completa, sin malla, sin grafica y sin ambas. Nunca
    trunca datos ni altera la ejecucion interna. No es una cota de memoria.
    """
    dto = a_dto_run_result(result, limits=limits, mesh_atol_mm=mesh_atol_mm)
    response = dto.model_dump_json(by_alias=True).encode("utf-8")
    if len(response) <= limits.max_response_bytes:
        return response
    mesh_available = dto.mesh.status in _AVAILABLE_MESH
    graph_available = dto.graph.status == GraphStatus.OK
    for drop_mesh, drop_graph in ((True, False), (False, True), (True, True)):
        if (drop_mesh and not mesh_available) or (drop_graph and not graph_available):
            continue
        candidate = _sin_secundarias(dto, mesh=drop_mesh, graph=drop_graph)
        response = candidate.model_dump_json(by_alias=True).encode("utf-8")
        if len(response) <= limits.max_response_bytes:
            return response
    limits.validar_respuesta(len(response))
    return response
