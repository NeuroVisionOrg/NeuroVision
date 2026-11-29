"""Validacion de snapshots reenviados; no requieren solver ni datos medicos."""

import json
from base64 import b64encode
from dataclasses import replace
from typing import Any
from uuid import uuid4

import numpy as np
import pytest
from pydantic import ValidationError

from capa_2_control.api.dto_resultado import RunResultDTO
from capa_2_control.api.dto_snapshot import RunSnapshotDTO, parsear_run_snapshot
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.geometria import InputMode


@pytest.fixture
def limits() -> ResourceLimits:
    return ResourceLimits(
        max_request_bytes=32_768,
        max_file_bytes=1024,
        max_json_bytes=16_384,
        max_decompressed_bytes=4096,
        max_axis_length=16,
        max_domain_elements=1024,
        max_roi_elements=64,
        max_unknowns=62,
        max_seeds=8,
        max_iterations=10,
        max_array_bytes=128,
        max_response_bytes=16_384,
        max_concurrent_requests=1,
    )


def _array(shape: list[int], data: bytes) -> dict[str, Any]:
    return {
        "dtype": "uint8",
        "shape": shape,
        "order": "C",
        "encoding": "base64",
        "data": b64encode(data).decode("ascii"),
    }


def _payload(mode: str = "2d") -> dict[str, Any]:
    geometry: dict[str, Any] = {
        "mode": mode,
        "original_shape": [4, 5],
        "work_shape": [4, 5],
        "source_format": "PNG",
    }
    roi: dict[str, int] = {"x_min": 1, "y_min": 1, "x_max": 4, "y_max": 3}
    seeds = [{"x": 1, "y": 1, "label": "background"}, {"x": 3, "y": 2, "label": "foreground"}]
    shape = [2, 3]
    data = b"\x00" * 5 + b"\x01"
    if mode == "3d":
        shape = [2, 2, 3]
        data = b"\x00" * 11 + b"\x01"
        transform = [[-1, 0, 0, 3], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        geometry = {
            "mode": mode,
            "original_shape": [4, 5, 6],
            "work_shape": [4, 5, 6],
            "source_format": "NIfTI",
            "H_original": transform,
            "H_work": np.eye(4).tolist(),
            "T_work_to_original": transform,
            "spacing_mm": [1.0, 1.0, 1.0],
            "units": "mm",
            "axis_codes": ["R", "A", "S"],
            "affine_source": "fixture",
        }
        roi = {"i_min": 1, "j_min": 2, "k_min": 1, "i_max": 3, "j_max": 4, "k_max": 4}
        seeds = [
            {"i": 1, "j": 2, "k": 1, "label": "background"},
            {"i": 2, "j": 3, "k": 3, "label": "foreground"},
        ]
    solver = {
        "method": "sor",
        "omega": 1.1,
        "rtol": 1e-6,
        "atol": 1e-10,
        "max_iterations": 3,
        "initialization": "zero",
        "stopping_threshold": 1e-6,
    }
    return {
        "contract_version": "2",
        "request_id": str(uuid4()),
        "run_id": str(uuid4()),
        "input_id": "a" * 64,
        "system_id": "b" * 64,
        "preparation_version": "fixture-v1",
        "geometry": geometry,
        "roi": roi,
        "seeds": seeds,
        "effective_model": {
            "beta": 2.0,
            "threshold": 0.5,
            "connectivity": 4 if mode == "2d" else 6,
            "boundary_policy": "roi_only_v1",
            "weight_policy": "intensity_exponential_v1",
            "normalization_policy": "roi_minmax_v1",
            "probability_atol": 0.0,
        },
        "effective_solver": solver,
        "normalization_record": {
            "minimum": 0.0,
            "maximum": 1.0,
            "policy": "roi_minmax_v1",
            "constant_intensity": False,
        },
        "solver": {
            **{k: v for k, v in solver.items() if k != "omega"},
            "omega_used": solver["omega"],
            "status": "CONVERGED",
            "iterations": 1,
            "sweeps": 1,
            "initial_residual": 1.0,
            "final_residual": 0.0,
            "residual_history": [1.0, 0.0],
            "elapsed_seconds": 0.01,
            "failure_code": None,
            "failed_at_sweep": None,
        },
        "reconstruction": {
            "status": "OK",
            "mask": _array(shape, data),
            "boundary_mask": _array(shape, data) if mode == "2d" else None,
            "touches_boundary": True,
            "warnings": [],
        },
    }


def _parse(payload: dict[str, Any], limits: ResourceLimits):
    return parsear_run_snapshot(json.dumps(payload).encode(), limits=limits, geometry_atol_mm=0.0)


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_snapshot_de_respuesta_sintetica(mode: str, limits: ResourceLimits) -> None:
    payload = _payload(mode)
    output = RunResultDTO.model_validate_json(
        json.dumps(
            {
                **payload,
                "mesh": {"status": "NOT_APPLICABLE"}
                if mode == "2d"
                else {"status": "UNAVAILABLE", "reason": "MESH_UNAVAILABLE"},
                "graph": {"status": "UNAVAILABLE", "reason": "GRAPH_UNAVAILABLE"},
                "errors": [],
                "warnings": [],
            }
        )
    )
    content = output.model_dump_json(exclude={"mesh", "graph", "errors", "warnings"}).encode()
    verified = parsear_run_snapshot(content, limits=limits, geometry_atol_mm=0.0)
    mask = verified.exigir_mascara()
    assert verified.snapshot.run_id == output.run_id
    assert verified.identidad.input_id == output.input_id
    assert verified.identidad.preparation_version == output.preparation_version
    assert verified.identidad.geometry is verified.geometry
    assert verified.geometry.mode == InputMode(mode)
    assert mask.shape == tuple(payload["reconstruction"]["mask"]["shape"])
    assert mask.dtype == np.dtype("bool") and not mask.flags.writeable
    assert int(mask.sum()) == 1 and bool(mask.flat[-1])
    assert (verified.boundary_mask is not None) == (mode == "2d")
    if mode == "3d":
        assert verified.geometry.spatial is not None
        np.testing.assert_array_equal(verified.geometry.spatial.h_work, np.eye(4))
        assert verified.geometry.spatial.t_work_to_original[0, 0] == -1


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_csv_diagnostico_puede_omitir_arreglos(mode: str, limits: ResourceLimits) -> None:
    payload = _payload(mode)
    payload["reconstruction"].update(mask=None, boundary_mask=None)
    snapshot = _parse(payload, limits)
    assert snapshot.mask is None and snapshot.boundary_mask is None
    assert snapshot.snapshot.reconstruction.status == "OK"
    with pytest.raises(ValueError, match="mascara valida"):
        snapshot.exigir_mascara()


@pytest.mark.parametrize("status", ["MAX_ITERATIONS", "NUMERICAL_FAILURE"])
def test_csv_no_convergente(status: str, limits: ResourceLimits) -> None:
    payload = _payload()
    diagnostic = payload["solver"]
    if status == "MAX_ITERATIONS":
        diagnostic.update(
            status=status, iterations=3, sweeps=3, residual_history=[1.0] * 4, final_residual=1.0
        )
    else:
        diagnostic.update(
            status=status,
            iterations=0,
            sweeps=0,
            initial_residual=None,
            final_residual=None,
            residual_history=[],
            failure_code="FIXTURE_FAILURE",
        )
    payload["reconstruction"].update(
        status="NOT_RUN", mask=None, boundary_mask=None, touches_boundary=None
    )
    snapshot = _parse(payload, limits)
    assert snapshot.snapshot.solver.status == status
    assert snapshot.mask is None
    with pytest.raises(ValueError):
        snapshot.exigir_mascara()


@pytest.mark.parametrize("field", ["mesh", "graph", "solution", "probability_map", "metrics"])
def test_rechaza_campos_no_admitidos(field: str, limits: ResourceLimits) -> None:
    payload = _payload()
    payload[field] = None
    with pytest.raises(ValidationError):
        _parse(payload, limits)


@pytest.mark.parametrize(
    "field,value",
    [
        ("contract_version", "1"),
        ("input_id", "invalid"),
        ("run_id", "invalid"),
    ],
)
def test_identidad_invalida(field: str, value: str, limits: ResourceLimits) -> None:
    payload = _payload()
    payload[field] = value
    with pytest.raises(ValidationError):
        _parse(payload, limits)


@pytest.mark.parametrize(
    "field,value",
    [
        ("connectivity", 6),
        ("beta", -1.0),
        ("probability_atol", 0.5),
    ],
)
def test_modelo_incoherente(field: str, value: float, limits: ResourceLimits) -> None:
    payload = _payload()
    payload["effective_model"][field] = value
    with pytest.raises(ValidationError):
        _parse(payload, limits)


@pytest.mark.parametrize("field,value", [("omega", 1.2), ("rtol", 1e-5), ("max_iterations", 4)])
def test_diagnostico_no_coincide_config(field: str, value: float, limits: ResourceLimits) -> None:
    payload = _payload()
    payload["effective_solver"][field] = value
    with pytest.raises(ValidationError):
        _parse(payload, limits)


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("invalid", ["nonbinary", "seed_fg", "seed_bg", "bad_base64", "shape"])
def test_mascara_invalida(mode: str, invalid: str, limits: ResourceLimits) -> None:
    payload = _payload(mode)
    mask = payload["reconstruction"]["mask"]
    shape = mask["shape"]
    size = int(np.prod(shape))
    data = bytearray(size)
    data[-1] = 1
    if invalid == "nonbinary":
        data[1] = 2
    elif invalid == "seed_fg":
        data[-1] = 0
    elif invalid == "seed_bg":
        data[0] = 1
    mask["data"] = b64encode(data).decode("ascii")
    if invalid == "bad_base64":
        mask["data"] = "!" + mask["data"][1:]
    elif invalid == "shape":
        mask["shape"] = [3, 2] if mode == "2d" else [3, 2, 2]
    with pytest.raises(ValueError):
        _parse(payload, limits)


def test_contorno_fuera_de_mascara(limits: ResourceLimits) -> None:
    payload = _payload()
    payload["reconstruction"]["boundary_mask"] = _array([2, 3], b"\x01" + b"\x00" * 5)
    with pytest.raises(ValueError, match="primer plano"):
        _parse(payload, limits)


def test_contacto_incoherente(limits: ResourceLimits) -> None:
    payload = _payload()
    payload["reconstruction"]["touches_boundary"] = False
    with pytest.raises(ValueError, match="contacto"):
        _parse(payload, limits)


def test_no_admite_solo_contorno(limits: ResourceLimits) -> None:
    payload = _payload()
    payload["reconstruction"]["mask"] = None
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_no_admite_mascara_sin_contorno_2d(limits: ResourceLimits) -> None:
    payload = _payload()
    payload["reconstruction"]["boundary_mask"] = None
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_no_admite_contorno_3d(limits: ResourceLimits) -> None:
    payload = _payload("3d")
    payload["reconstruction"]["boundary_mask"] = payload["reconstruction"]["mask"]
    with pytest.raises(ValidationError):
        _parse(payload, limits)


@pytest.mark.parametrize("field", ["H_work", "H_original", "T_work_to_original"])
def test_geometria_incoherente(field: str, limits: ResourceLimits) -> None:
    payload = _payload("3d")
    payload["geometry"][field][0][3] += 1
    with pytest.raises(ValueError):
        _parse(payload, limits)


@pytest.mark.parametrize(
    "field,code",
    [
        ("max_json_bytes", ResourceCode.PAYLOAD_LIMIT),
        ("max_axis_length", ResourceCode.DECOMPRESSED_LIMIT),
        ("max_domain_elements", ResourceCode.DECOMPRESSED_LIMIT),
        ("max_roi_elements", ResourceCode.ROI_LIMIT),
        ("max_unknowns", ResourceCode.ROI_LIMIT),
        ("max_seeds", ResourceCode.ROI_LIMIT),
        ("max_iterations", ResourceCode.INVALID_SOLVER_CONFIG),
        ("max_array_bytes", ResourceCode.PAYLOAD_LIMIT),
    ],
)
def test_limites(field: str, code: ResourceCode, limits: ResourceLimits) -> None:
    with pytest.raises(ResourceLimitError) as caught:
        _parse(_payload(), replace(limits, **{field: 1}))
    assert caught.value.code == code


def test_json_limite_antes_de_parsear(limits: ResourceLimits) -> None:
    with pytest.raises(ResourceLimitError) as caught:
        parsear_run_snapshot(
            b"invalid", limits=replace(limits, max_json_bytes=1), geometry_atol_mm=0
        )
    assert caught.value.code == ResourceCode.PAYLOAD_LIMIT


def test_schema_excluye_salidas_privadas() -> None:
    schema = RunSnapshotDTO.model_json_schema(by_alias=True)
    for field in ("solution", "probability_map", "mesh", "graph"):
        assert field not in schema["properties"]


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_no_admite_mascara_sin_convergencia(mode: str, limits: ResourceLimits) -> None:
    payload = _payload(mode)
    payload["solver"].update(
        status="MAX_ITERATIONS",
        iterations=3,
        sweeps=3,
        final_residual=1.0,
        residual_history=[1.0] * 4,
    )
    with pytest.raises(ValidationError, match="incompatible con SOR"):
        _parse(payload, limits)


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_no_admite_semillas_repetidas(mode: str, limits: ResourceLimits) -> None:
    payload = _payload(mode)
    payload["seeds"].append(payload["seeds"][0])
    with pytest.raises(ValidationError):
        _parse(payload, limits)


@pytest.mark.parametrize("atol", [-1.0, float("inf"), float("nan"), True])
def test_tolerancia_geometrica_invalida(atol: float, limits: ResourceLimits) -> None:
    with pytest.raises(ValueError, match="tolerancia geometrica invalida"):
        parsear_run_snapshot(
            json.dumps(_payload("3d")).encode(), limits=limits, geometry_atol_mm=atol
        )
