"""CT-04/05: orquestacion con dobles, no validacion del Random Walker real."""

from base64 import b64decode
from dataclasses import replace
from hashlib import sha256
from math import prod
from uuid import uuid4

import numpy as np
import pytest
from scipy.sparse import csr_array

from capa_2_control.casos_uso.ejecucion_segmentacion import (
    GraphStatus,
    MeshExecutionStatus,
    OperacionesSegmentacion,
    ReconstructionStatus,
    ejecutar_segmentacion,
)
from capa_2_control.casos_uso.preparacion_segmentacion import SolicitudSegmentacion
from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.recursos import ResourceLimits
from contratos.admision import DataReadLimits
from contratos.datos import DecodedData, PreviewData
from contratos.fallos_segmentacion import (
    GraphError,
    MeshError,
    ReconstructionError,
    SystemBuildCode,
    SystemBuildError,
)
from contratos.geometria import InputGeometry, InputMode, SpatialGeometry
from contratos.imagen import ImageData, ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import (
    ModelConfig,
    NormalizationRecord,
    PreparedROI,
    ReconstructionContext,
    SystemBuildResult,
    calcular_digest_sistema,
    forma_roi,
)
from contratos.resultados import SolverResult, SolverStatus
from contratos.segmentacion import SegmentationResult, VolumeSegmentationResult
from contratos.seleccion import Selection
from contratos.servicios import ExportResult, MeshData, MeshResult, MeshStatus
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig, SolverMethod
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection, VolumeData

_CONTENT = b"synthetic fixture, not a medical image"
_PNG = b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGNgYGAAAAAEAAH2FzhVAAAAAElFTkSuQmCC"
)


@pytest.fixture
def limits() -> ResourceLimits:
    return ResourceLimits(
        max_request_bytes=4096,
        max_file_bytes=128,
        max_json_bytes=1024,
        max_decompressed_bytes=512,
        max_axis_length=8,
        max_domain_elements=64,
        max_roi_elements=16,
        max_unknowns=14,
        max_seeds=8,
        max_iterations=10,
        max_array_bytes=128,
        max_response_bytes=4096,
        max_concurrent_requests=1,
    )


def _geometry(mode: InputMode) -> InputGeometry:
    if mode == InputMode.TWO_D:
        return InputGeometry(mode, (3, 4), (3, 4), "PNG")
    affine = np.eye(4, dtype=np.float64)
    spatial = SpatialGeometry(
        h_original=affine,
        h_work=affine,
        t_work_to_original=np.eye(4, dtype=np.int64),
        spacing_mm=(1.0, 1.0, 1.0),
        axis_codes=("R", "A", "S"),
        affine_source="fixture",
        atol_mm=1e-8,
    )
    return InputGeometry(mode, (3, 4, 3), (3, 4, 3), "NIfTI", spatial)


def _request(mode: InputMode) -> SolicitudSegmentacion:
    selection: Selection
    if mode == InputMode.TWO_D:
        selection = (
            ROISelection(1, 1, 3, 3),
            SeedSelection((Seed(1, 1, SeedLabel.BACKGROUND), Seed(2, 2, SeedLabel.FOREGROUND))),
        )
    else:
        selection = (
            ROI3DSelection(1, 1, 1, 3, 3, 3),
            Seed3DSelection(
                (Seed3D(1, 1, 1, SeedLabel.BACKGROUND), Seed3D(2, 2, 2, SeedLabel.FOREGROUND))
            ),
        )
    return SolicitudSegmentacion(
        request_id=uuid4(),
        input_id=sha256(_CONTENT).hexdigest(),
        preparation_version="fixture-v1",
        mode=mode,
        work_shape=_geometry(mode).work_shape,
        selection=selection,
        model=ModelConfig(beta=2.0),
        solver=SolverConfig(method=SolverMethod.SOR, omega=1.1, max_iterations=10),
    )


class TranslationDouble:
    def __init__(self, calls: list[str], fault: str = "") -> None:
        self.calls = calls
        self.fault = fault
        self.build: SystemBuildResult | None = None

    def leer_datos(self, content: bytes, mode: InputMode, *, limits: DataReadLimits) -> DecodedData:
        self.calls.append("leer")
        geometry = _geometry(mode)
        return DecodedData(
            geometry, np.ones(geometry.work_shape, dtype=np.uint8), sha256(content).hexdigest()
        )

    def previsualizar(self, data: DecodedData) -> PreviewData:
        self.calls.append("preview")
        return PreviewData(
            data.geometry,
            np.zeros(data.geometry.work_shape, dtype=np.uint8),
            1.0,
            1.0,
            data.source_digest,
            "fixture-v1",
            ("CONSTANT_INTENSITY",),
        )

    def preparar_roi(self, data: DecodedData, selection: Selection) -> PreparedROI:
        self.calls.append("preparar")
        roi, _seeds = selection
        shape = forma_roi(data.geometry, roi)
        values = np.zeros(shape, dtype=np.float32)
        normalized: ImageData | VolumeData
        if isinstance(roi, ROISelection):
            normalized = ImageData(values, data.geometry.source_format, "roi_minmax_v1")
        else:
            normalized = VolumeData(
                values, data.geometry.source_format, "roi_minmax_v1", data.geometry, roi.origin
            )
        return PreparedROI(
            data.geometry,
            roi,
            normalized,
            NormalizationRecord(1.0, 1.0),
            np.array([0, prod(shape) - 1], dtype=np.int64),
            np.array([0, 1], dtype=np.uint8),
        )

    def construir_sistema(
        self, prepared: PreparedROI, model_config: ModelConfig
    ) -> SystemBuildResult:
        self.calls.append("construir")
        if self.fault == "build":
            raise SystemBuildError(SystemBuildCode.UNSEEDED_COMPONENT)
        shape = forma_roi(prepared.geometry, prepared.roi)
        unknown = np.arange(1, prod(shape) - 1, dtype=np.int64)
        context = ReconstructionContext(
            geometry=prepared.geometry,
            roi=prepared.roi,
            shape=shape,
            seed_flat_indices=prepared.seed_flat_indices,
            seed_values=prepared.seed_values,
            unknown_flat_indices=unknown,
            normalization_record=prepared.normalization_record,
            model_config=model_config,
        )
        system = LinearSystem(csr_array(np.eye(unknown.size)), np.full(unknown.size, 0.4))
        self.build = SystemBuildResult(system, context, calcular_digest_sistema(system))
        return self.build

    def reconstruir(
        self, context: ReconstructionContext, result: SolverResult
    ) -> SegmentationResult | VolumeSegmentationResult:
        self.calls.append("reconstruir")
        if self.fault == "reconstruction":
            raise ReconstructionError("fixture")
        if self.fault == "unexpected":
            raise RuntimeError("fixture")
        assert result.solution is not None
        assert not result.solution.flags.writeable
        flat = np.empty(prod(context.shape), dtype=np.float64)
        flat[context.seed_flat_indices] = context.seed_values
        flat[context.unknown_flat_indices] = np.clip(result.solution, 0, 1)
        if self.fault == "seed":
            flat[0] = 1
        if self.fault == "probability":
            flat[1] = 0.1
        if self.fault == "diagnostic":
            result = replace(result)
        threshold = context.model_config.threshold
        p = flat.reshape(context.shape)
        mask = p >= threshold
        if isinstance(context.roi, ROISelection):
            return SegmentationResult(
                context.geometry, context.roi, threshold, p, mask, mask.copy(), result, True
            )
        return VolumeSegmentationResult(
            context.geometry, context.roi, threshold, p, mask, result, True
        )


class NumericalDouble:
    def __init__(self, calls: list[str], status: SolverStatus, fault: str = "") -> None:
        self.calls = calls
        self.status = status
        self.fault = fault
        self.system: LinearSystem | None = None
        self.config: SolverConfig | None = None
        self.result: SolverResult | None = None

    def resolver_sor(self, system: LinearSystem, config: SolverConfig) -> SolverResult:
        self.calls.append("resolver")
        self.system, self.config = system, config
        if self.fault == "mutate":
            system.A.data = system.A.data.copy()
            system.A.data[0] = 2.0
        initial = float(np.linalg.norm(system.b))
        history = (initial, 0.0)
        solution = np.full(system.n + int(self.fault == "length"), 0.4)
        failure = None
        failed_at = None
        if self.status == SolverStatus.MAX_ITERATIONS:
            history = (initial,) * (config.max_iterations + 1)
        if self.status == SolverStatus.NUMERICAL_FAILURE:
            history = () if self.fault == "initial_failure" else (initial,)
            failure = "FIXTURE_FAILURE"
            failed_at = 1 if history else None
        iterations = max(0, len(history) - 1)
        self.result = SolverResult(
            method=config.method,
            status=self.status,
            solution=solution if self.status == SolverStatus.CONVERGED else None,
            iterations=iterations,
            sweeps=iterations,
            initial_residual=history[0] if history else None,
            final_residual=history[-1] if history else None,
            residual_history=history,
            elapsed_seconds=0.01,
            omega_used=1.2 if self.fault == "config" else config.omega,
            rtol=config.rtol,
            atol=config.atol,
            max_iterations=config.max_iterations,
            stopping_threshold=max(config.atol, config.rtol * initial),
            initialization="zero",
            failure_code=failure,
            failed_at_sweep=failed_at,
        )
        return self.result


class ServiceDouble:
    def __init__(self, calls: list[str], mesh_fault: str = "", graph_fault: str = "") -> None:
        self.calls = calls
        self.mesh_fault = mesh_fault
        self.graph_fault = graph_fault
        self.graph_input: SolverResult | None = None

    def generar_malla(self, result: VolumeSegmentationResult) -> MeshResult:
        self.calls.append("malla")
        if self.mesh_fault == "exception":
            raise MeshError("fixture")
        if self.mesh_fault == "unavailable":
            return MeshResult(MeshStatus.UNAVAILABLE, reason="fixture")
        if self.mesh_fault == "failed":
            return MeshResult(MeshStatus.FAILED, reason="fixture")
        partial = self.mesh_fault != "boundary"
        mesh = MeshData(
            np.array([[1, 1, 1], [2, 1, 1], [1, 2, 1]], dtype=np.float64),
            np.array([[0, 1, 2]], dtype=np.int64),
            partial,
        )
        return MeshResult(MeshStatus.PARTIAL if partial else MeshStatus.OK, mesh)

    def generar_grafica(self, result: SolverResult) -> ExportResult | None:
        self.calls.append("grafica")
        self.graph_input = result
        if self.graph_fault == "exception":
            raise GraphError("fixture")
        if self.graph_fault == "unavailable":
            return None
        if self.graph_fault == "type":
            return ExportResult("graph.csv", "text/csv", b"fixture")
        if self.graph_fault == "signature":
            return ExportResult("graph.png", "image/png", b"fixture")
        return ExportResult("graph.png", "image/png", _PNG)


@pytest.mark.parametrize("mode", list(InputMode))
def test_orden_comun(mode: InputMode, limits: ResourceLimits) -> None:
    calls: list[str] = []
    request = _request(mode)
    translation = TranslationDouble(calls)
    numerical = NumericalDouble(calls, SolverStatus.CONVERGED)
    services = ServiceDouble(calls)
    result = ejecutar_segmentacion(
        _CONTENT,
        request,
        limits,
        OperacionesSegmentacion(translation, numerical, services),
        probability_atol=0.0,
    )
    expected = ["leer", "preview", "preparar", "construir", "resolver", "reconstruir"]
    if mode == InputMode.THREE_D:
        expected.append("malla")
    assert calls == [*expected, "grafica"]
    assert translation.build is not None
    assert numerical.system is translation.build.system
    assert numerical.config is request.solver
    assert result.system_id == translation.build.system_digest
    assert result.geometry is translation.build.context.geometry
    assert result.solicitud is request
    assert result.preview_warnings == ("CONSTANT_INTENSITY",)
    assert result.reconstruction_status == ReconstructionStatus.OK
    assert result.reconstruction is not None
    assert result.reconstruction.solver_result is result.solver is services.graph_input
    assert result.mesh_status == (
        MeshExecutionStatus.PARTIAL
        if mode == InputMode.THREE_D
        else MeshExecutionStatus.NOT_APPLICABLE
    )
    assert result.graph_status == GraphStatus.OK
    assert result.error_codes == ()


@pytest.mark.parametrize("mode", list(InputMode))
@pytest.mark.parametrize(
    ("status", "fault"),
    [
        (SolverStatus.MAX_ITERATIONS, ""),
        (SolverStatus.NUMERICAL_FAILURE, ""),
        (SolverStatus.NUMERICAL_FAILURE, "initial_failure"),
    ],
)
def test_no_convergencia(
    mode: InputMode, status: SolverStatus, fault: str, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    numerical = NumericalDouble(calls, status, fault)
    services = ServiceDouble(calls)
    result = ejecutar_segmentacion(
        _CONTENT,
        _request(mode),
        limits,
        OperacionesSegmentacion(TranslationDouble(calls), numerical, services),
        probability_atol=0.0,
    )
    assert calls == ["leer", "preview", "preparar", "construir", "resolver", "grafica"]
    assert result.solver is numerical.result is services.graph_input
    assert result.reconstruction_status == ReconstructionStatus.NOT_RUN
    assert result.reconstruction is None and result.mesh is None
    assert result.mesh_status == (
        MeshExecutionStatus.NOT_RUN
        if mode == InputMode.THREE_D
        else MeshExecutionStatus.NOT_APPLICABLE
    )
    assert result.error_codes == (status.value,)


@pytest.mark.parametrize("fault", ["reconstruction", "seed", "probability", "diagnostic"])
def test_reconstruccion_fallida_conserva_diagnostico(fault: str, limits: ResourceLimits) -> None:
    calls: list[str] = []
    numerical = NumericalDouble(calls, SolverStatus.CONVERGED)
    services = ServiceDouble(calls)
    result = ejecutar_segmentacion(
        _CONTENT,
        _request(InputMode.THREE_D),
        limits,
        OperacionesSegmentacion(TranslationDouble(calls, fault), numerical, services),
        probability_atol=0.0,
    )
    assert result.solver.converged and services.graph_input is result.solver
    assert result.reconstruction_status == ReconstructionStatus.FAILED
    assert result.reconstruction is None and result.mesh is None
    assert result.mesh_status == MeshExecutionStatus.NOT_RUN
    assert result.error_codes == ("RECONSTRUCTION_FAILED",)
    assert "malla" not in calls and calls[-1] == "grafica"


@pytest.mark.parametrize(
    ("fault", "status"),
    [
        ("unavailable", MeshExecutionStatus.UNAVAILABLE),
        ("failed", MeshExecutionStatus.FAILED),
        ("exception", MeshExecutionStatus.FAILED),
        ("boundary", MeshExecutionStatus.FAILED),
    ],
)
def test_malla_fallida_conserva_mascara(
    fault: str, status: MeshExecutionStatus, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    result = ejecutar_segmentacion(
        _CONTENT,
        _request(InputMode.THREE_D),
        limits,
        OperacionesSegmentacion(
            TranslationDouble(calls),
            NumericalDouble(calls, SolverStatus.CONVERGED),
            ServiceDouble(calls, mesh_fault=fault),
        ),
        probability_atol=0.0,
    )
    assert result.reconstruction_status == ReconstructionStatus.OK
    assert result.mesh_status == status
    assert result.mesh is not None and result.mesh.mesh is None
    assert result.graph_status == GraphStatus.OK
    assert result.error_codes == (f"MESH_{status.value}",)


@pytest.mark.parametrize(
    ("fault", "status"),
    [
        ("unavailable", GraphStatus.UNAVAILABLE),
        ("exception", GraphStatus.FAILED),
        ("type", GraphStatus.FAILED),
        ("signature", GraphStatus.FAILED),
    ],
)
def test_grafica_fallida_conserva_resultado(
    fault: str, status: GraphStatus, limits: ResourceLimits
) -> None:
    calls: list[str] = []
    result = ejecutar_segmentacion(
        _CONTENT,
        _request(InputMode.THREE_D),
        limits,
        OperacionesSegmentacion(
            TranslationDouble(calls),
            NumericalDouble(calls, SolverStatus.CONVERGED),
            ServiceDouble(calls, graph_fault=fault),
        ),
        probability_atol=0.0,
    )
    assert result.reconstruction_status == ReconstructionStatus.OK
    assert result.mesh_status == MeshExecutionStatus.PARTIAL
    assert result.graph_status == status and result.graph is None
    assert result.error_codes == (("GRAPH_FAILED",) if status == GraphStatus.FAILED else ())


@pytest.mark.parametrize("fault", ["mutate", "length", "config"])
def test_resultado_numerico_incoherente_no_se_publica(fault: str, limits: ResourceLimits) -> None:
    calls: list[str] = []
    operations = OperacionesSegmentacion(
        TranslationDouble(calls),
        NumericalDouble(calls, SolverStatus.CONVERGED, fault),
        ServiceDouble(calls),
    )
    with pytest.raises(RuntimeError):
        ejecutar_segmentacion(
            _CONTENT, _request(InputMode.TWO_D), limits, operations, probability_atol=0.0
        )
    assert calls[-1] == "resolver"


@pytest.mark.parametrize("tolerance", [-0.1, 0.5, float("nan"), True])
def test_tolerancia_invalida_no_inicia(tolerance: float, limits: ResourceLimits) -> None:
    calls: list[str] = []
    operations = OperacionesSegmentacion(
        TranslationDouble(calls),
        NumericalDouble(calls, SolverStatus.CONVERGED),
        ServiceDouble(calls),
    )
    with pytest.raises(ValueError, match="Tolerancia"):
        ejecutar_segmentacion(
            _CONTENT, _request(InputMode.TWO_D), limits, operations, probability_atol=tolerance
        )
    assert not calls


def test_rechazo_de_identidad_no_inicia(limits: ResourceLimits) -> None:
    calls: list[str] = []
    operations = OperacionesSegmentacion(
        TranslationDouble(calls),
        NumericalDouble(calls, SolverStatus.CONVERGED),
        ServiceDouble(calls),
    )
    request = replace(_request(InputMode.TWO_D), input_id="0" * 64)
    with pytest.raises(InputMismatchError):
        ejecutar_segmentacion(_CONTENT, request, limits, operations, probability_atol=0.0)
    assert not calls


def test_rechazo_de_construccion_no_resuelve(limits: ResourceLimits) -> None:
    calls: list[str] = []
    operations = OperacionesSegmentacion(
        TranslationDouble(calls, "build"),
        NumericalDouble(calls, SolverStatus.CONVERGED),
        ServiceDouble(calls),
    )
    with pytest.raises(SystemBuildError) as caught:
        ejecutar_segmentacion(
            _CONTENT, _request(InputMode.TWO_D), limits, operations, probability_atol=0.0
        )
    assert caught.value.code == SystemBuildCode.UNSEEDED_COMPONENT
    assert calls[-1] == "construir"


def test_fallo_inesperado_no_se_oculta(limits: ResourceLimits) -> None:
    calls: list[str] = []
    operations = OperacionesSegmentacion(
        TranslationDouble(calls, "unexpected"),
        NumericalDouble(calls, SolverStatus.CONVERGED),
        ServiceDouble(calls),
    )
    with pytest.raises(RuntimeError, match="fixture"):
        ejecutar_segmentacion(
            _CONTENT, _request(InputMode.TWO_D), limits, operations, probability_atol=0.0
        )
    assert calls[-1] == "reconstruir"
