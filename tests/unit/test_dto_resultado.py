"""Composicion de la respuesta v2 y presupuesto exacto, con datos sinteticos."""

import json
from base64 import b64decode
from dataclasses import replace
from uuid import uuid4

import numpy as np
import pytest
from pydantic import ValidationError

from capa_2_control.api.dto_resultado import (
    RunResultDTO,
    a_dto_run_result,
    serializar_run_result_acotado,
)
from capa_2_control.api.errores import DiagnosticMessage
from capa_2_control.casos_uso.ejecucion_segmentacion import GraphStatus, ResultadoEjecucion
from capa_2_control.casos_uso.preparacion_segmentacion import SolicitudSegmentacion
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.geometria import InputGeometry, InputMode, SpatialGeometry
from contratos.imagen import ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import ModelConfig, NormalizationRecord
from contratos.resultados import SolverResult, SolverStatus
from contratos.segmentacion import SegmentationResult, VolumeSegmentationResult
from contratos.seleccion import Selection
from contratos.servicios import ExportResult, MeshData, MeshResult, MeshStatus
from contratos.solver import SolverConfig, SolverMethod
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection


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
        max_array_bytes=16_384,
        max_response_bytes=32_768,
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


def _complete(mode: InputMode = InputMode.THREE_D) -> ResultadoEjecucion:
    result = _execution(mode)
    graph = ExportResult("internal.png", "image/png", b"\x89PNG\r\n\x1a\n" + b"a" * 4096)
    if mode == InputMode.THREE_D:
        # Fixture de transporte, no superficie anatomica ni extraccion de malla.
        vertices = np.tile(np.array([[1.0, 2.0, 3.0], [2.0, 2.0, 3.0], [1.0, 3.0, 3.0]]), (96, 1))
        faces = np.arange(len(vertices), dtype=np.int64).reshape(-1, 3)
        mesh = MeshData(vertices, faces, True, ("internal warning",))
        result = replace(result, mesh=MeshResult(MeshStatus.PARTIAL, mesh))
    return replace(result, graph=graph, graph_status=GraphStatus.OK)


def _body(result: ResultadoEjecucion, limits: ResourceLimits) -> bytes:
    return serializar_run_result_acotado(result, limits, mesh_atol_mm=0.0)


def _dto(result: ResultadoEjecucion, limits: ResourceLimits) -> RunResultDTO:
    return a_dto_run_result(result, limits=limits, mesh_atol_mm=0.0)


def _codes(messages: tuple[DiagnosticMessage, ...]) -> set[tuple[str, str]]:
    return {(message.stage, message.code) for message in messages}


@pytest.mark.parametrize("mode", list(InputMode))
def test_respuesta_completa(mode: InputMode, limits: ResourceLimits) -> None:
    result = _complete(mode)
    body = _body(result, limits)
    payload = json.loads(body)
    assert set(payload) == {
        "contract_version",
        "request_id",
        "run_id",
        "input_id",
        "preparation_version",
        "system_id",
        "geometry",
        "roi",
        "seeds",
        "effective_model",
        "effective_solver",
        "normalization_record",
        "solver",
        "reconstruction",
        "mesh",
        "graph",
        "errors",
        "warnings",
    }
    assert payload["contract_version"] == "2"
    assert payload["request_id"] == str(result.solicitud.request_id)
    assert payload["run_id"] == str(result.run_id)
    assert payload["input_id"] == result.solicitud.input_id
    assert payload["system_id"] == result.system_id
    assert payload["preparation_version"] == result.solicitud.preparation_version
    assert payload["effective_model"]["connectivity"] == (4 if mode == InputMode.TWO_D else 6)
    assert payload["effective_model"]["beta"] == result.solicitud.model.beta
    assert payload["effective_model"]["probability_atol"] == result.probability_atol
    assert payload["effective_solver"]["omega"] == result.solver.omega_used
    assert payload["effective_solver"]["stopping_threshold"] == result.solver.stopping_threshold
    assert payload["solver"]["residual_history"] == list(result.solver.residual_history)
    assert payload["errors"] == []
    assert result.reconstruction is not None
    assert b64decode(payload["reconstruction"]["mask"]["data"]) == (
        result.reconstruction.mask.astype(np.uint8).tobytes(order="C")
    )
    assert result.graph is not None
    assert b64decode(payload["graph"]["png_base64"]) == result.graph.content
    assert RunResultDTO.model_validate_json(body) == _dto(result, limits)
    assert b'"solution"' not in body and b'"probability_map"' not in body
    assert b'"success"' not in body and b"internal.png" not in body


def test_geometria_3d_y_seleccion_global(limits: ResourceLimits) -> None:
    result = _complete()
    dto = _dto(result, limits)
    data = json.loads(_body(result, limits))
    geometry = data["geometry"]
    assert geometry["H_original"] == np.eye(4).tolist()
    assert geometry["H_work"] == np.eye(4).tolist()
    assert geometry["T_work_to_original"] == np.eye(4, dtype=np.int64).tolist()
    assert geometry["axis_codes"] == ["R", "A", "S"]
    assert geometry["spacing_mm"] == [1.0, 1.0, 1.0]
    assert data["roi"] == {"i_min": 1, "j_min": 2, "k_min": 3, "i_max": 3, "j_max": 5, "k_max": 7}
    assert data["seeds"][1] == {"i": 2, "j": 4, "k": 6, "label": "foreground"}
    assert dto.reconstruction.mask is not None and dto.reconstruction.mask.shape == (2, 3, 4)
    assert data["mesh"]["status"] == "PARTIAL"
    assert data["mesh"]["frame"] == "RAS+"
    assert data["mesh"]["units"] == "mm"


def test_advertencias_controladas(limits: ResourceLimits) -> None:
    result = replace(
        _complete(),
        preview_warnings=("C:/private/patient.png",),
        normalization_record=NormalizationRecord(3.0, 3.0),
    )
    body = _body(result, limits)
    dto = RunResultDTO.model_validate_json(body)
    assert b"private" not in body and b"internal warning" not in body
    assert b"FIXTURE_BOUNDARY" not in body
    assert dto.normalization_record.constant_intensity
    assert _codes(dto.warnings) == {
        ("preview", "PREVIEW_WARNING"),
        ("normalization", "CONSTANT_INTENSITY"),
        ("reconstruction", "ROI_BOUNDARY_CONTACT"),
        ("reconstruction", "RECONSTRUCTION_WARNING"),
        ("mesh", "MESH_PARTIAL"),
        ("mesh", "MESH_WARNING"),
    }
    assert all(w.request_id == dto.request_id for w in dto.warnings)


@pytest.mark.parametrize("mode", list(InputMode))
@pytest.mark.parametrize("status", [SolverStatus.MAX_ITERATIONS, SolverStatus.NUMERICAL_FAILURE])
def test_no_convergencia_conserva_diagnostico_y_grafica(
    mode: InputMode, status: SolverStatus, limits: ResourceLimits
) -> None:
    result = _complete(mode)
    solver = _solver(result.solicitud.solver, status, 1)
    result = replace(result, solver=solver, reconstruction=None, mesh=None)
    dto = _dto(result, limits)
    assert dto.solver.status == status
    assert dto.solver.residual_history == solver.residual_history
    assert dto.reconstruction.status == "NOT_RUN" and dto.reconstruction.mask is None
    assert dto.mesh.status == ("NOT_APPLICABLE" if mode == InputMode.TWO_D else "NOT_RUN")
    assert dto.graph.status == "OK"
    assert _codes(dto.errors) == {("solver", status.value)}


@pytest.mark.parametrize("mode", list(InputMode))
def test_fallo_reconstruccion(limits: ResourceLimits, mode: InputMode) -> None:
    result = replace(_complete(mode), reconstruction=None, mesh=None)
    dto = _dto(result, limits)
    assert dto.solver.status == "CONVERGED"
    assert dto.reconstruction.status == "FAILED" and dto.reconstruction.mask is None
    assert dto.mesh.status == ("NOT_APPLICABLE" if mode == InputMode.TWO_D else "NOT_RUN")
    assert _codes(dto.errors) == {("reconstruction", "RECONSTRUCTION_FAILED")}
    assert dto.graph.status == "OK"


@pytest.mark.parametrize("status", [MeshStatus.FAILED, MeshStatus.UNAVAILABLE])
def test_fallo_malla_preserva_mascara(status: MeshStatus, limits: ResourceLimits) -> None:
    result = replace(_complete(), mesh=MeshResult(status, reason="private path"))
    body = _body(result, limits)
    dto = RunResultDTO.model_validate_json(body)
    assert dto.reconstruction.status == "OK"
    assert dto.mesh.status == status.value
    assert ("mesh", f"MESH_{status.value}") in _codes(dto.errors)
    assert b"private path" not in body


@pytest.mark.parametrize("status", [GraphStatus.UNAVAILABLE, GraphStatus.FAILED])
def test_grafica_ausente_no_elimina_malla(status: GraphStatus, limits: ResourceLimits) -> None:
    result = replace(_complete(), graph=None, graph_status=status)
    dto = _dto(result, limits)
    assert dto.mesh.status == "PARTIAL" and dto.reconstruction.status == "OK"
    assert ("graph", f"GRAPH_{status.value}") in _codes((*dto.errors, *dto.warnings))


def test_presupuesto_exacto_utf8(limits: ResourceLimits) -> None:
    result = _complete(InputMode.TWO_D)
    result = replace(result, solicitud=replace(result.solicitud, preparation_version="versión"))
    full = _body(result, limits)
    assert len(full) > len(full.decode("utf-8"))
    assert _body(result, replace(limits, max_response_bytes=len(full))) == full
    dto = RunResultDTO.model_validate_json(
        _body(result, replace(limits, max_response_bytes=len(full) - 1))
    )
    assert dto.graph.reason == "PAYLOAD_LIMIT"
    assert dto.reconstruction.status == "OK"


def test_limite_combinado_prioriza_grafica(limits: ResourceLimits) -> None:
    result = _complete()
    full = _body(result, limits)
    cap = len(full) - 1
    limited = _body(result, replace(limits, max_response_bytes=cap))
    dto = RunResultDTO.model_validate_json(limited)
    assert len(limited) <= cap
    assert dto.mesh.status == "UNAVAILABLE" and dto.mesh.reason == "PAYLOAD_LIMIT"
    assert dto.graph.status == "OK"
    assert ("mesh", "PAYLOAD_LIMIT") in _codes(dto.errors)
    assert ("mesh", "MESH_PARTIAL") not in _codes(dto.warnings)
    assert dto.reconstruction == _dto(result, limits).reconstruction
    assert result.mesh is not None and result.mesh.status == MeshStatus.PARTIAL


def test_limite_combinado_conserva_malla_si_solo_cabe_esta(limits: ResourceLimits) -> None:
    result = _complete()
    assert result.graph is not None
    result = replace(result, graph=replace(result.graph, content=result.graph.content * 3))
    mesh_only = replace(result, graph=None, graph_status=GraphStatus.UNAVAILABLE)
    # The PAYLOAD_LIMIT message is longer than GRAPH_UNAVAILABLE; leave margin.
    cap = len(_body(mesh_only, limits)) + 100
    dto = RunResultDTO.model_validate_json(_body(result, replace(limits, max_response_bytes=cap)))
    assert dto.mesh.status == "PARTIAL" and dto.graph.reason == "PAYLOAD_LIMIT"
    assert dto.reconstruction.status == "OK"


def test_limite_combinado_retirar_ambas(limits: ResourceLimits) -> None:
    result = _complete()
    without = replace(
        result,
        graph=None,
        graph_status=GraphStatus.UNAVAILABLE,
        mesh=MeshResult(MeshStatus.UNAVAILABLE, reason="fixture"),
    )
    cap = len(_body(without, limits)) + 150
    response = _body(result, replace(limits, max_response_bytes=cap))
    dto = RunResultDTO.model_validate_json(response)
    assert len(response) <= cap
    assert dto.mesh.reason == dto.graph.reason == "PAYLOAD_LIMIT"
    assert dto.reconstruction == _dto(result, limits).reconstruction
    assert dto.solver == _dto(result, limits).solver
    assert ("mesh", "PAYLOAD_LIMIT") in _codes(dto.errors)
    assert ("graph", "PAYLOAD_LIMIT") in _codes(dto.warnings)


def test_limite_individual_malla_no_descarta_grafica(limits: ResourceLimits) -> None:
    dto = RunResultDTO.model_validate_json(_body(_complete(), replace(limits, max_array_bytes=128)))
    assert dto.mesh.reason == "PAYLOAD_LIMIT" and dto.graph.status == "OK"
    assert ("mesh", "PAYLOAD_LIMIT") in _codes(dto.errors)


@pytest.mark.parametrize("cap", [1, 256, 1024])
def test_respuesta_minima_excede_limite(limits: ResourceLimits, cap: int) -> None:
    with pytest.raises(ResourceLimitError) as error:
        _body(_complete(), replace(limits, max_response_bytes=cap))
    assert error.value.code == ResourceCode.PAYLOAD_LIMIT


def test_no_trunca_mascara(limits: ResourceLimits) -> None:
    with pytest.raises(ResourceLimitError) as error:
        _body(_complete(), replace(limits, max_array_bytes=1))
    assert error.value.code == ResourceCode.PAYLOAD_LIMIT


@pytest.mark.parametrize(
    "field, value",
    [
        ("input_id", "invalid"),
        ("system_id", "invalid"),
        ("preparation_version", " "),
    ],
)
def test_identificadores_invalidos(limits: ResourceLimits, field: str, value: str) -> None:
    result = _complete()
    if field == "system_id":
        result = replace(result, system_id=value)
    else:
        result = replace(result, solicitud=replace(result.solicitud, **{field: value}))
    with pytest.raises(ValidationError):
        _dto(result, limits)


@pytest.mark.parametrize("field, value", [("omega", 1.5), ("rtol", 1e-5), ("max_iterations", 9)])
def test_configuracion_no_corresponde(
    limits: ResourceLimits, field: str, value: float | int
) -> None:
    result = _complete()
    result = replace(
        result,
        solicitud=replace(
            result.solicitud, solver=replace(result.solicitud.solver, **{field: value})
        ),
    )
    with pytest.raises(ValidationError, match="configuracion efectiva"):
        _dto(result, limits)


@pytest.mark.parametrize("field, value", [("mode", InputMode.TWO_D), ("work_shape", (1, 2, 3))])
def test_geometria_no_corresponde(limits: ResourceLimits, field: str, value: object) -> None:
    result = _complete()
    result = replace(result, solicitud=replace(result.solicitud, **{field: value}))
    with pytest.raises(ValueError, match="geometria incompatible"):
        _dto(result, limits)


@pytest.mark.parametrize("field, value", [("probability_atol", 0.5), ("probability_atol", -0.01)])
def test_margen_no_valido(limits: ResourceLimits, field: str, value: float) -> None:
    with pytest.raises(ValidationError):
        _dto(replace(_complete(), **{field: value}), limits)


@pytest.mark.parametrize(
    "section, field, value",
    [
        ("effective_model", "connectivity", 4),
        ("effective_solver", "omega", 1.6),
        ("normalization_record", "constant_intensity", True),
        ("reconstruction", "status", "NOT_RUN"),
    ],
)
def test_dto_rechaza_incoherencias(
    limits: ResourceLimits, section: str, field: str, value: object
) -> None:
    payload = json.loads(_body(_complete(), limits))
    payload[section][field] = value
    with pytest.raises(ValidationError):
        RunResultDTO.model_validate_json(json.dumps(payload))


def test_dto_rechaza_mensaje_de_otra_solicitud(limits: ResourceLimits) -> None:
    payload = json.loads(_body(_complete(), limits))
    payload["warnings"][0]["request_id"] = str(uuid4())
    with pytest.raises(ValidationError, match="otra solicitud"):
        RunResultDTO.model_validate_json(json.dumps(payload))


def test_geometria_3d_inversion_preservada(limits: ResourceLimits) -> None:
    result = _complete()
    transform = np.eye(4, dtype=np.int64)
    transform[0, 0] = -1
    transform[0, 3] = 3
    affine = transform.astype(np.float64)
    spatial = SpatialGeometry(
        h_original=affine,
        h_work=np.eye(4),
        t_work_to_original=transform,
        spacing_mm=(1.0, 1.0, 1.0),
        axis_codes=("R", "A", "S"),
        affine_source="fixture",
        atol_mm=0.0,
    )
    geometry = replace(result.geometry, spatial=spatial)
    assert result.reconstruction is not None
    result = replace(
        result, geometry=geometry, reconstruction=replace(result.reconstruction, geometry=geometry)
    )
    data = json.loads(_body(result, limits))
    assert data["geometry"]["T_work_to_original"] == transform.tolist()
    assert data["geometry"]["H_original"] == affine.tolist()
    assert data["geometry"]["H_work"] == np.eye(4).tolist()
    assert data["roi"]["i_min"] == 1


def test_estado_not_run_incompatible_con_convergencia(limits: ResourceLimits) -> None:
    payload = json.loads(_body(_complete(InputMode.TWO_D), limits))
    payload["reconstruction"] = {
        "status": "NOT_RUN",
        "mask": None,
        "boundary_mask": None,
        "touches_boundary": None,
        "warnings": [],
    }
    with pytest.raises(ValidationError, match="estado de reconstruccion incompatible"):
        RunResultDTO.model_validate_json(json.dumps(payload))


def test_malla_no_aplicable_en_3d_con_reconstruccion(limits: ResourceLimits) -> None:
    payload = json.loads(_body(_complete(), limits))
    payload["mesh"] = {
        "status": "NOT_APPLICABLE",
        "vertices": None,
        "faces": None,
        "frame": None,
        "units": None,
        "reason": None,
        "warnings": [],
    }
    with pytest.raises(ValidationError, match="estado de malla incompatible"):
        RunResultDTO.model_validate_json(json.dumps(payload))


def test_presupuesto_no_reemplaza_motivo_de_fallo(limits: ResourceLimits) -> None:
    result = replace(_complete(), mesh=MeshResult(MeshStatus.FAILED, reason="fixture"))
    full = _body(result, limits)
    limited = _body(result, replace(limits, max_response_bytes=len(full) - 1))
    dto = RunResultDTO.model_validate_json(limited)
    assert dto.mesh.reason == "MESH_FAILED"
    assert dto.graph.reason == "PAYLOAD_LIMIT"
    assert _codes(dto.errors) == {("mesh", "MESH_FAILED")}


def test_schema_salida_no_publica_vectores_privados() -> None:
    schema = json.dumps(RunResultDTO.model_json_schema(by_alias=True))
    assert '"H_work"' in schema
    assert '"solution"' not in schema
    assert '"probability_map"' not in schema
    assert '"success"' not in schema
