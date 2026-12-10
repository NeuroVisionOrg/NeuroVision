"""Transporte de mascaras sinteticas, no pruebas del algoritmo segmentador."""

import json
from dataclasses import replace
from uuid import uuid4

import numpy as np
import pytest
from pydantic import ValidationError

from capa_2_control.api import dto_reconstruccion
from capa_2_control.api.dto_arreglos import ArrayDTO, decodificar_arreglo
from capa_2_control.api.dto_reconstruccion import ReconstructionDTO, a_dto_reconstruccion
from capa_2_control.casos_uso.ejecucion_segmentacion import (
    GraphStatus,
    ReconstructionStatus,
    ResultadoEjecucion,
)
from capa_2_control.casos_uso.preparacion_segmentacion import SolicitudSegmentacion
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.geometria import InputGeometry, InputMode, SpatialGeometry
from contratos.imagen import ROISelection, Seed, SeedLabel, SeedSelection
from contratos.reconstruccion import ModelConfig, NormalizationRecord
from contratos.resultados import SolverResult, SolverStatus
from contratos.segmentacion import SegmentationResult, VolumeSegmentationResult
from contratos.seleccion import Selection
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
        max_array_bytes=64,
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


def _execution(mode: InputMode) -> ResultadoEjecucion:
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


@pytest.mark.parametrize("mode", list(InputMode))
def test_transporte_local_ida_vuelta(mode: InputMode, limits: ResourceLimits) -> None:
    result = _execution(mode)
    reconstruction = result.reconstruction
    assert reconstruction is not None
    original = reconstruction.mask.copy()
    dto = a_dto_reconstruccion(result, limits=limits)
    assert dto.status == ReconstructionStatus.OK
    assert dto.mask is not None and dto.mask.dtype == "uint8"
    assert dto.mask.shape == ((3, 4) if mode == InputMode.TWO_D else (2, 3, 4))
    assert dto.mask.order == "C" and dto.mask.encoding == "base64"
    assert dto.touches_boundary is True
    assert dto.warnings == ("FIXTURE_BOUNDARY",)
    restored = decodificar_arreglo(dto.mask, max_bytes=limits.max_array_bytes)
    np.testing.assert_array_equal(restored, original.astype(np.uint8))
    assert set(restored.ravel().tolist()) == {0, 1}
    if isinstance(reconstruction, SegmentationResult):
        assert dto.boundary_mask is not None
        boundary = decodificar_arreglo(dto.boundary_mask, max_bytes=limits.max_array_bytes)
        np.testing.assert_array_equal(boundary, reconstruction.boundary_mask)
    else:
        assert dto.boundary_mask is None
    wire = dto.model_dump_json()
    assert ReconstructionDTO.model_validate_json(wire) == dto
    assert set(json.loads(wire)) == {
        "status",
        "mask",
        "boundary_mask",
        "touches_boundary",
        "warnings",
    }
    np.testing.assert_array_equal(reconstruction.mask, original)
    assert reconstruction.mask.dtype == np.dtype("bool")


@pytest.mark.parametrize("mode", list(InputMode))
@pytest.mark.parametrize("status", list(SolverStatus))
def test_ausencia_no_inventa_mascara(
    mode: InputMode, status: SolverStatus, limits: ResourceLimits
) -> None:
    result = _execution(mode)
    solver = _solver(result.solicitud.solver, status, 1)
    result = replace(result, solver=solver, reconstruction=None)
    dto = a_dto_reconstruccion(result, limits=limits)
    expected = (
        ReconstructionStatus.FAILED
        if status == SolverStatus.CONVERGED
        else ReconstructionStatus.NOT_RUN
    )
    assert dto.status == expected
    assert dto.mask is None and dto.boundary_mask is None and dto.touches_boundary is None
    assert dto.warnings == ()


@pytest.mark.parametrize("mode", list(InputMode))
@pytest.mark.parametrize("budget", ["array", "response"])
def test_limites_antes_de_codificar(
    mode: InputMode, budget: str, limits: ResourceLimits, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = _execution(mode)
    reconstruction = result.reconstruction
    assert reconstruction is not None
    size = reconstruction.mask.size
    base64_size = 4 * ((size + 2) // 3)
    if mode == InputMode.TWO_D:
        base64_size *= 2
    limits = (
        replace(limits, max_array_bytes=size - 1)
        if budget == "array"
        else replace(limits, max_response_bytes=base64_size - 1)
    )

    def no_codificar(*_args: object, **_kwargs: object) -> ArrayDTO:
        pytest.fail("no debe codificar despues de superar el presupuesto")

    monkeypatch.setattr(dto_reconstruccion, "codificar_arreglo", no_codificar)
    with pytest.raises(ResourceLimitError) as exc:
        a_dto_reconstruccion(result, limits=limits)
    assert exc.value.code == ResourceCode.PAYLOAD_LIMIT


@pytest.mark.parametrize("mode", list(InputMode))
def test_presupuesto_exacto_de_arreglos(mode: InputMode, limits: ResourceLimits) -> None:
    result = _execution(mode)
    reconstruction = result.reconstruction
    assert reconstruction is not None
    size = reconstruction.mask.size
    encoded = 4 * ((size + 2) // 3) * (2 if mode == InputMode.TWO_D else 1)
    limits = replace(limits, max_array_bytes=size, max_response_bytes=encoded)
    assert a_dto_reconstruccion(result, limits=limits).status == ReconstructionStatus.OK


@pytest.mark.parametrize("fault", ["solver", "geometry", "mode", "shape", "roi", "threshold"])
def test_rechaza_correspondencia_incoherente(fault: str, limits: ResourceLimits) -> None:
    result = _execution(InputMode.TWO_D)
    request = result.solicitud
    if fault == "solver":
        result = replace(result, solver=replace(result.solver))
    elif fault == "geometry":
        result = replace(result, geometry=replace(result.geometry))
    elif fault == "mode":
        result = replace(result, solicitud=replace(request, mode=InputMode.THREE_D))
    elif fault == "shape":
        result = replace(result, solicitud=replace(request, work_shape=(7, 8)))
    elif fault == "roi":
        selection = (ROISelection(1, 1, 5, 4), request.selection[1])
        result = replace(result, solicitud=replace(request, selection=selection))
    else:
        result = replace(result, solicitud=replace(request, model=ModelConfig(2.0, 0.6)))
    with pytest.raises(ValueError, match="incompatible"):
        a_dto_reconstruccion(result, limits=limits)


def test_no_convergencia_con_mascara_es_incoherente(limits: ResourceLimits) -> None:
    result = _execution(InputMode.TWO_D)
    solver = _solver(result.solicitud.solver, SolverStatus.MAX_ITERATIONS, 1)
    with pytest.raises(ValueError, match="incompatible"):
        a_dto_reconstruccion(replace(result, solver=solver), limits=limits)


@pytest.mark.parametrize("fault", ["mask", "probabilities", "boundary"])
def test_rechaza_mutaciones_antes_de_publicar(fault: str, limits: ResourceLimits) -> None:
    result = _execution(InputMode.TWO_D)
    reconstruction = result.reconstruction
    assert isinstance(reconstruction, SegmentationResult)
    if fault == "mask":
        reconstruction.mask[0, 0] = True
    elif fault == "probabilities":
        reconstruction.probability_map[0, 0] = np.nan
    else:
        reconstruction.boundary_mask[0, 0] = True
    with pytest.raises(ValueError):
        a_dto_reconstruccion(result, limits=limits)


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "FAILED"},
        {"status": "NOT_RUN"},
        {"mask": None},
        {"boundary_mask": None},
        {"touches_boundary": None},
        {"touches_boundary": "true"},
        {"probability_map": []},
    ],
)
def test_modelo_rechaza_combinaciones_invalidas(
    changes: dict[str, object], limits: ResourceLimits
) -> None:
    dto = a_dto_reconstruccion(_execution(InputMode.TWO_D), limits=limits)
    wire = dto.model_dump(mode="json")
    wire.update(changes)
    with pytest.raises(ValidationError):
        ReconstructionDTO.model_validate_json(json.dumps(wire))


def test_no_contorno_2d_en_3d(limits: ResourceLimits) -> None:
    dto = a_dto_reconstruccion(_execution(InputMode.THREE_D), limits=limits)
    wire = dto.model_dump(mode="json")
    wire["boundary_mask"] = wire["mask"]
    with pytest.raises(ValidationError, match="3D"):
        ReconstructionDTO.model_validate_json(json.dumps(wire))


@pytest.mark.parametrize("field", ["mask", "boundary_mask"])
def test_rechaza_dtype_no_binario_de_transporte(field: str, limits: ResourceLimits) -> None:
    dto = a_dto_reconstruccion(_execution(InputMode.TWO_D), limits=limits)
    wire = dto.model_dump(mode="json")
    wire[field] = {
        "dtype": "float32_le",
        "shape": [1, 1],
        "order": "C",
        "encoding": "base64",
        "data": "AAAAAA==",
    }
    with pytest.raises(ValidationError):
        ReconstructionDTO.model_validate_json(json.dumps(wire))


def test_rechaza_contorno_con_otra_forma(limits: ResourceLimits) -> None:
    dto = a_dto_reconstruccion(_execution(InputMode.TWO_D), limits=limits)
    wire = dto.model_dump(mode="json")
    wire["boundary_mask"]["shape"] = [4, 3]
    with pytest.raises(ValidationError, match="contorno"):
        ReconstructionDTO.model_validate_json(json.dumps(wire))


def test_preserva_contorno_distinto_de_mascara(limits: ResourceLimits) -> None:
    result = _execution(InputMode.TWO_D)
    reconstruction = result.reconstruction
    assert isinstance(reconstruction, SegmentationResult)
    p = np.ones((3, 4), dtype=np.float64)
    p[0, 0] = 0.0
    boundary = np.zeros((3, 4), dtype=np.bool_)
    boundary[0, 1] = boundary[1, 0] = True
    solver = replace(result.solver, solution=p.ravel()[1:-1].copy())
    reconstruction = replace(
        reconstruction,
        probability_map=p,
        mask=p >= 0.5,
        boundary_mask=boundary,
        solver_result=solver,
    )
    dto = a_dto_reconstruccion(
        replace(result, solver=solver, reconstruction=reconstruction), limits=limits
    )
    assert dto.boundary_mask is not None and dto.mask is not None
    assert dto.mask.data != dto.boundary_mask.data
    np.testing.assert_array_equal(decodificar_arreglo(dto.boundary_mask, max_bytes=64), boundary)


def test_contacto_falso_no_se_confunde_con_null(limits: ResourceLimits) -> None:
    result = _execution(InputMode.TWO_D)
    reconstruction = result.reconstruction
    assert isinstance(reconstruction, SegmentationResult)
    p = np.full((3, 4), 0.25, dtype=np.float64)
    p[0, 0] = 0.0
    p[1, 1] = 1.0
    mask = p >= 0.5
    reconstruction = replace(
        reconstruction,
        probability_map=p,
        mask=mask,
        boundary_mask=mask.copy(),
        touches_boundary=False,
    )
    selection = (
        reconstruction.roi,
        SeedSelection((Seed(2, 1, SeedLabel.BACKGROUND), Seed(3, 2, SeedLabel.FOREGROUND))),
    )
    result = replace(
        result,
        reconstruction=reconstruction,
        solicitud=replace(result.solicitud, selection=selection),
    )
    dto = a_dto_reconstruccion(result, limits=limits)
    assert dto.touches_boundary is False
    assert json.loads(dto.model_dump_json())["touches_boundary"] is False
