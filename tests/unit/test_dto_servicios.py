"""Transporte de salidas de Servicios con contratos y datos sinteticos."""

from base64 import b64decode
from dataclasses import replace
from uuid import uuid4

import numpy as np
import pytest
from pydantic import ValidationError

from capa_2_control.api import dto_servicios
from capa_2_control.api.dto_arreglos import decodificar_arreglo
from capa_2_control.api.dto_servicios import GraphDTO, MeshDTO, a_dto_grafica, a_dto_malla
from capa_2_control.casos_uso.ejecucion_segmentacion import (
    GraphStatus,
    MeshExecutionStatus,
    ResultadoEjecucion,
)
from capa_2_control.casos_uso.preparacion_segmentacion import SolicitudSegmentacion
from capa_2_control.recursos import ResourceLimits
from contratos.geometria import InputGeometry, InputMode, SpatialGeometry
from contratos.imagen import ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import ModelConfig, NormalizationRecord
from contratos.resultados import SolverResult, SolverStatus
from contratos.segmentacion import SegmentationResult, VolumeSegmentationResult
from contratos.seleccion import Selection
from contratos.servicios import ExportResult, MeshData, MeshResult, MeshStatus
from contratos.solver import SolverConfig, SolverMethod
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection

_PNG = b"\x89PNG\r\n\x1a\nfixture"


@pytest.fixture
def limits() -> ResourceLimits:
    return ResourceLimits(
        max_request_bytes=4096,
        max_file_bytes=128,
        max_json_bytes=1024,
        max_decompressed_bytes=4096,
        max_axis_length=16,
        max_domain_elements=1024,
        max_roi_elements=128,
        max_unknowns=126,
        max_seeds=8,
        max_iterations=10,
        max_array_bytes=256,
        max_response_bytes=4096,
        max_concurrent_requests=1,
    )


def _solver(config: SolverConfig, status: SolverStatus, n: int) -> SolverResult:
    history = (1.0, 0.0)
    if status == SolverStatus.MAX_ITERATIONS:
        history = (1.0,) * (config.max_iterations + 1)
    elif status == SolverStatus.NUMERICAL_FAILURE:
        history = ()
    iterations = max(0, len(history) - 1)
    return SolverResult(
        method=config.method,
        status=status,
        solution=np.full(n, 0.25) if status == SolverStatus.CONVERGED else None,
        iterations=iterations,
        sweeps=iterations,
        initial_residual=history[0] if history else None,
        final_residual=history[-1] if history else None,
        residual_history=history,
        elapsed_seconds=0.01,
        omega_used=config.omega,
        rtol=config.rtol,
        atol=config.atol,
        max_iterations=config.max_iterations,
        stopping_threshold=max(config.atol, config.rtol),
        initialization="zero",
        failure_code="FIXTURE_FAILURE" if status == SolverStatus.NUMERICAL_FAILURE else None,
    )


def _geometry_selection(mode: InputMode) -> tuple[InputGeometry, Selection]:
    if mode == InputMode.TWO_D:
        geometry = InputGeometry(mode, (6, 8), (6, 8), "PNG")
        return geometry, (
            ROISelection(2, 1, 6, 4),
            SeedSelection((Seed(2, 1, SeedLabel.BACKGROUND), Seed(5, 3, SeedLabel.FOREGROUND))),
        )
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
    geometry = InputGeometry(mode, (4, 6, 8), (4, 6, 8), "NIfTI", spatial)
    return geometry, (
        ROI3DSelection(1, 2, 3, 3, 5, 7),
        Seed3DSelection(
            (Seed3D(1, 2, 3, SeedLabel.BACKGROUND), Seed3D(2, 4, 6, SeedLabel.FOREGROUND))
        ),
    )


def _execution(mode: InputMode = InputMode.THREE_D) -> ResultadoEjecucion:
    geometry, selection = _geometry_selection(mode)
    roi = selection[0]
    config = SolverConfig(method=SolverMethod.SOR, omega=1.1, max_iterations=10)
    model = ModelConfig(beta=2.0)
    shape = (roi.height, roi.width) if isinstance(roi, ROISelection) else roi.shape
    probabilities = np.full(shape, 0.25, dtype=np.float64, order="F")
    probabilities.flat[0] = 0.0
    probabilities.flat[-1] = 1.0
    mask = probabilities >= model.threshold
    solver = _solver(config, SolverStatus.CONVERGED, mask.size - 2)
    reconstruction: SegmentationResult | VolumeSegmentationResult
    if isinstance(roi, ROISelection):
        reconstruction = SegmentationResult(
            geometry,
            roi,
            model.threshold,
            probabilities,
            mask,
            mask.copy(),
            solver,
            True,
            ("FIXTURE_BOUNDARY",),
        )
    else:
        reconstruction = VolumeSegmentationResult(
            geometry,
            roi,
            model.threshold,
            probabilities,
            mask,
            solver,
            True,
            ("FIXTURE_BOUNDARY",),
        )
    return ResultadoEjecucion(
        run_id=uuid4(),
        solicitud=SolicitudSegmentacion(
            request_id=uuid4(),
            input_id="a" * 64,
            preparation_version="fixture-v1",
            mode=mode,
            work_shape=geometry.work_shape,
            selection=selection,
            model=model,
            solver=config,
        ),
        system_id="b" * 64,
        geometry=geometry,
        normalization_record=NormalizationRecord(0.0, 1.0),
        probability_atol=0.0,
        solver=solver,
        reconstruction=reconstruction,
        mesh=None,
        graph_status=GraphStatus.UNAVAILABLE,
        graph=None,
        preview_warnings=(),
    )


def _mesh(*, partial: bool = True) -> MeshData:
    return MeshData(
        vertices=np.array([[1.0, 2.0, 3.0], [2.0, 2.0, 3.0], [1.0, 3.0, 3.0]]),
        faces=np.array([[0, 2, 1]], dtype=np.int64),
        touches_boundary=partial,
        warnings=("FIXTURE_MESH",),
    )


def _with_mesh(mesh: MeshData) -> ResultadoEjecucion:
    result = _execution()
    if not mesh.touches_boundary:
        reconstruction = result.reconstruction
        assert isinstance(reconstruction, VolumeSegmentationResult)
        # Solo fixture de transporte: ampliar ROI para disponer de un voxel interior.
        roi = ROI3DSelection(1, 1, 1, 4, 4, 4)
        p = np.full(roi.shape, 0.25)
        p[0, 0, 0] = 0.0
        p[1, 1, 1] = 1.0
        solver = _solver(result.solicitud.solver, SolverStatus.CONVERGED, p.size - 2)
        reconstruction = replace(
            reconstruction,
            roi=roi,
            probability_map=p,
            mask=p >= 0.5,
            solver_result=solver,
            touches_boundary=False,
        )
        selection = (
            roi,
            Seed3DSelection(
                (Seed3D(1, 1, 1, SeedLabel.BACKGROUND), Seed3D(2, 2, 2, SeedLabel.FOREGROUND))
            ),
        )
        result = replace(
            result,
            solver=solver,
            reconstruction=reconstruction,
            solicitud=replace(result.solicitud, selection=selection),
        )
    status = MeshStatus.PARTIAL if mesh.touches_boundary else MeshStatus.OK
    return replace(result, mesh=MeshResult(status, mesh))


@pytest.mark.parametrize("partial", [True, False])
def test_malla_ida_vuelta(partial: bool, limits: ResourceLimits) -> None:
    mesh = _mesh(partial=partial)
    dto = a_dto_malla(_with_mesh(mesh), limits=limits, mesh_atol_mm=0.0)
    assert dto.status == (MeshExecutionStatus.PARTIAL if partial else MeshExecutionStatus.OK)
    assert (dto.frame, dto.units, dto.reason) == ("RAS+", "mm", None)
    assert dto.warnings == mesh.warnings
    assert dto.vertices is not None and dto.faces is not None
    assert dto.vertices.dtype == "float32_le" and dto.faces.dtype == "uint32_le"
    assert dto.vertices.shape == (3, 3) and dto.faces.shape == (1, 3)
    vertices = decodificar_arreglo(dto.vertices, max_bytes=limits.max_array_bytes)
    faces = decodificar_arreglo(dto.faces, max_bytes=limits.max_array_bytes)
    np.testing.assert_array_equal(vertices, mesh.vertices)
    np.testing.assert_array_equal(faces, mesh.faces)
    assert mesh.vertices.dtype == np.dtype("float64")
    assert mesh.faces.dtype == np.dtype("int64")
    assert MeshDTO.model_validate_json(dto.model_dump_json()) == dto


def test_malla_no_aplicable_2d(limits: ResourceLimits) -> None:
    dto = a_dto_malla(_execution(InputMode.TWO_D), limits=limits, mesh_atol_mm=0)
    assert dto == MeshDTO(status=MeshExecutionStatus.NOT_APPLICABLE)


@pytest.mark.parametrize(
    "status", [SolverStatus.MAX_ITERATIONS, SolverStatus.NUMERICAL_FAILURE, SolverStatus.CONVERGED]
)
def test_malla_no_ejecutada_sin_reconstruccion(
    status: SolverStatus, limits: ResourceLimits
) -> None:
    result = _execution()
    result = replace(
        result, solver=_solver(result.solicitud.solver, status, 22), reconstruction=None
    )
    assert a_dto_malla(result, limits=limits, mesh_atol_mm=0) == MeshDTO(
        status=MeshExecutionStatus.NOT_RUN
    )


@pytest.mark.parametrize("status", [MeshStatus.UNAVAILABLE, MeshStatus.FAILED])
def test_malla_conserva_estado_sin_publicar_motivo_interno(
    status: MeshStatus, limits: ResourceLimits
) -> None:
    result = replace(_execution(), mesh=MeshResult(status, reason="fixture private path"))
    dto = a_dto_malla(result, limits=limits, mesh_atol_mm=0)
    assert dto.status.value == status.value
    assert dto.reason == f"MESH_{status.value}"
    assert dto.vertices is None and dto.faces is None
    assert "private path" not in dto.model_dump_json()


def test_malla_ausente_con_reconstruccion_valida(limits: ResourceLimits) -> None:
    dto = a_dto_malla(_execution(), limits=limits, mesh_atol_mm=0)
    assert dto == MeshDTO(status=MeshExecutionStatus.FAILED, reason="MESH_INVALID_DATA")


def test_malla_motivo_controlado_de_frontera(limits: ResourceLimits) -> None:
    result = replace(
        _execution(), mesh=MeshResult(MeshStatus.FAILED, reason="MESH_BOUNDARY_MISMATCH")
    )
    dto = a_dto_malla(result, limits=limits, mesh_atol_mm=0)
    assert dto == MeshDTO(status=MeshExecutionStatus.FAILED, reason="MESH_INVALID_DATA")


def test_malla_contacto_incoherente(limits: ResourceLimits) -> None:
    result = replace(_execution(), mesh=MeshResult(MeshStatus.OK, _mesh(partial=False)))
    dto = a_dto_malla(result, limits=limits, mesh_atol_mm=0)
    assert dto == MeshDTO(status=MeshExecutionStatus.FAILED, reason="MESH_INVALID_DATA")


@pytest.mark.parametrize("mode", list(InputMode))
def test_malla_incoherente_no_se_oculta(mode: InputMode, limits: ResourceLimits) -> None:
    mesh = MeshResult(MeshStatus.PARTIAL, _mesh())
    result = replace(_execution(mode), mesh=mesh, reconstruction=None)
    with pytest.raises(ValueError):
        a_dto_malla(result, limits=limits, mesh_atol_mm=0)


@pytest.mark.parametrize("atol", [float("nan"), float("inf"), -1.0, True])
def test_tolerancia_malla_invalida(atol: float, limits: ResourceLimits) -> None:
    with pytest.raises(ValueError, match="tolerancia"):
        a_dto_malla(_with_mesh(_mesh()), limits=limits, mesh_atol_mm=atol)


@pytest.mark.parametrize("atol", [0.0, 1e-5])
def test_conversion_float32_mide_error_absoluto(atol: float, limits: ResourceLimits) -> None:
    original = _mesh()
    mesh = replace(original, vertices=original.vertices + 0.1)
    result = _with_mesh(mesh)
    dto = a_dto_malla(result, limits=limits, mesh_atol_mm=atol)
    if atol == 0:
        assert dto == MeshDTO(status=MeshExecutionStatus.UNAVAILABLE, reason="MESH_PRECISION_LIMIT")
    else:
        assert dto.status == MeshExecutionStatus.PARTIAL
        assert dto.vertices is not None
        restored = decodificar_arreglo(dto.vertices, max_bytes=limits.max_array_bytes)
        assert np.max(np.linalg.norm(restored - mesh.vertices, axis=1)) <= atol
    np.testing.assert_array_equal(mesh.vertices, original.vertices + 0.1)


def test_tolerancia_euclidiana_no_por_componente(limits: ResourceLimits) -> None:
    original = _mesh()
    mesh = replace(original, vertices=original.vertices + 1e-8)
    dto = a_dto_malla(_with_mesh(mesh), limits=limits, mesh_atol_mm=1.1e-8)
    assert dto.reason == "MESH_PRECISION_LIMIT"


def test_subnormal_no_se_confunde_con_error_cero(limits: ResourceLimits) -> None:
    mesh = _mesh()
    mesh.vertices[:, 2] = 1e-200
    dto = a_dto_malla(_with_mesh(mesh), limits=limits, mesh_atol_mm=0)
    assert dto.reason == "MESH_PRECISION_LIMIT"


def test_conversion_no_permite_inf(limits: ResourceLimits) -> None:
    mesh = replace(_mesh(), vertices=np.array([[1e39, 0, 0], [1e39, 1, 0], [1e39, 0, 1]]))
    dto = a_dto_malla(_with_mesh(mesh), limits=limits, mesh_atol_mm=1e40)
    assert dto.reason == "MESH_PRECISION_LIMIT"


def test_conversion_no_colapsa_triangulo_aun_con_margen(limits: ResourceLimits) -> None:
    mesh = replace(
        _mesh(),
        vertices=np.array([[1e8, 0, 0], [1e8 + 1, 0, 0], [1e8, 1, 0]]),
    )
    dto = a_dto_malla(_with_mesh(mesh), limits=limits, mesh_atol_mm=2.0)
    assert dto.reason == "MESH_PRECISION_LIMIT"


@pytest.mark.parametrize("fault", ["negative", "range", "nan", "degenerate"])
def test_malla_mutada_despues_del_contrato(fault: str, limits: ResourceLimits) -> None:
    mesh = _mesh()
    result = _with_mesh(mesh)
    if fault == "negative":
        mesh.faces[0, 0] = -1
    elif fault == "range":
        mesh.faces[0, 0] = 2**32
    elif fault == "nan":
        mesh.vertices[0, 0] = np.nan
    else:
        mesh.faces[0, 0] = mesh.faces[0, 1]
    dto = a_dto_malla(result, limits=limits, mesh_atol_mm=0)
    assert dto == MeshDTO(status=MeshExecutionStatus.FAILED, reason="MESH_INVALID_DATA")


@pytest.mark.parametrize(
    "limits_field,value", [("max_array_bytes", 35), ("max_response_bytes", 63)]
)
def test_limite_malla_antes_de_codificar(
    limits_field: str, value: int, limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        pytest.fail("no debe convertir ni codificar")

    monkeypatch.setattr(dto_servicios, "codificar_arreglo", fail)
    monkeypatch.setattr(dto_servicios, "_vertices_transportables", fail)
    bounded = replace(limits, **{limits_field: value})
    dto = a_dto_malla(_with_mesh(_mesh()), limits=bounded, mesh_atol_mm=0)
    assert dto == MeshDTO(status=MeshExecutionStatus.UNAVAILABLE, reason="PAYLOAD_LIMIT")


def test_limite_malla_exactamente_suficiente(limits: ResourceLimits) -> None:
    bounded = replace(limits, max_array_bytes=36, max_response_bytes=64)
    dto = a_dto_malla(_with_mesh(_mesh()), limits=bounded, mesh_atol_mm=0)
    assert dto.status == MeshExecutionStatus.PARTIAL


@pytest.mark.parametrize(
    "status",
    [
        MeshExecutionStatus.OK,
        MeshExecutionStatus.PARTIAL,
        MeshExecutionStatus.UNAVAILABLE,
        MeshExecutionStatus.FAILED,
    ],
)
def test_malla_dto_exige_datos_o_motivo(status: MeshExecutionStatus) -> None:
    with pytest.raises(ValidationError):
        MeshDTO(status=status)


def test_malla_dto_rechaza_dtype_y_estado_incompatibles(limits: ResourceLimits) -> None:
    dto = a_dto_malla(_with_mesh(_mesh()), limits=limits, mesh_atol_mm=0)
    with pytest.raises(ValidationError):
        MeshDTO.model_validate(dto.model_dump() | {"faces": dto.vertices})
    with pytest.raises(ValidationError):
        MeshDTO.model_validate(dto.model_dump() | {"status": MeshExecutionStatus.NOT_RUN})


def _with_graph() -> ResultadoEjecucion:
    return replace(
        _execution(), graph_status=GraphStatus.OK, graph=ExportResult("plot.png", "image/png", _PNG)
    )


def test_grafica_conserva_png_y_no_nombre(limits: ResourceLimits) -> None:
    result = _with_graph()
    dto = a_dto_grafica(result, limits=limits)
    assert dto.status == GraphStatus.OK and dto.reason is None
    assert dto.png_base64 is not None and b64decode(dto.png_base64) == _PNG
    assert "plot.png" not in dto.model_dump_json()
    assert GraphDTO.model_validate_json(dto.model_dump_json()) == dto


def test_grafica_disponible_sin_convergencia(limits: ResourceLimits) -> None:
    result = _with_graph()
    result = replace(
        result,
        solver=_solver(result.solicitud.solver, SolverStatus.MAX_ITERATIONS, 22),
        reconstruction=None,
    )
    assert a_dto_grafica(result, limits=limits).status == GraphStatus.OK


@pytest.mark.parametrize("status", [GraphStatus.UNAVAILABLE, GraphStatus.FAILED])
def test_grafica_ausente(status: GraphStatus, limits: ResourceLimits) -> None:
    dto = a_dto_grafica(replace(_execution(), graph_status=status), limits=limits)
    assert dto == GraphDTO(status=status, reason=f"GRAPH_{status.value}")


@pytest.mark.parametrize(
    "graph",
    [
        None,
        ExportResult("plot.csv", "text/csv", _PNG),
        ExportResult("plot.png", "image/png", b"not PNG"),
    ],
)
def test_grafica_formato_invalido(graph: ExportResult | None, limits: ResourceLimits) -> None:
    dto = a_dto_grafica(replace(_with_graph(), graph=graph), limits=limits)
    assert dto == GraphDTO(status=GraphStatus.FAILED, reason="GRAPH_INVALID_FORMAT")


def test_grafica_estado_incoherente(limits: ResourceLimits) -> None:
    with pytest.raises(ValueError):
        a_dto_grafica(replace(_with_graph(), graph_status=GraphStatus.FAILED), limits=limits)


def test_limite_grafica_antes_de_codificar(
    limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        pytest.fail("no debe codificar")

    monkeypatch.setattr(dto_servicios, "b64encode", fail)
    dto = a_dto_grafica(_with_graph(), limits=replace(limits, max_response_bytes=19))
    assert dto == GraphDTO(status=GraphStatus.UNAVAILABLE, reason="PAYLOAD_LIMIT")


def test_limite_grafica_exactamente_suficiente(limits: ResourceLimits) -> None:
    dto = a_dto_grafica(_with_graph(), limits=replace(limits, max_response_bytes=20))
    assert dto.status == GraphStatus.OK


@pytest.mark.parametrize("status", list(GraphStatus))
def test_grafica_dto_exige_datos_o_motivo(status: GraphStatus) -> None:
    with pytest.raises(ValidationError):
        GraphDTO(status=status)


def test_grafica_dto_rechaza_prefijo_y_estado_incompatibles() -> None:
    with pytest.raises(ValidationError):
        GraphDTO(status=GraphStatus.OK, png_base64="invalid=")
    with pytest.raises(ValidationError):
        GraphDTO(status=GraphStatus.FAILED, png_base64="iVBORw0KGg==", reason="GRAPH_FAILED")
