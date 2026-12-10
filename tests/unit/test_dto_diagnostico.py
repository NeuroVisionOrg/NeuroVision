"""CT-04/05: transporte de diagnosticos sinteticos, no exactitud de SOR."""

import json
from dataclasses import replace

import numpy as np
import pytest
from pydantic import ValidationError

from capa_2_control.api.dto_diagnostico import SolverDiagnosticDTO, a_dto_solver
from contratos.resultados import SolverResult, SolverStatus
from contratos.solver import SolverMethod


def _resultado() -> SolverResult:
    return SolverResult(
        method=SolverMethod.SOR,
        status=SolverStatus.CONVERGED,
        solution=np.array([0.25, 0.75], dtype=np.float64),
        iterations=2,
        sweeps=2,
        initial_residual=1.0,
        final_residual=1e-7,
        residual_history=(1.0, 1.2, 1e-7),
        elapsed_seconds=0.025,
        omega_used=1.2,
        rtol=1e-6,
        atol=1e-10,
        max_iterations=2,
        stopping_threshold=1e-6,
        initialization="zero",
    )


def _maximo() -> SolverResult:
    return replace(
        _resultado(),
        status=SolverStatus.MAX_ITERATIONS,
        solution=None,
        final_residual=0.1,
        residual_history=(1.0, 1.2, 0.1),
    )


def _fallo_inicial() -> SolverResult:
    return replace(
        _resultado(),
        status=SolverStatus.NUMERICAL_FAILURE,
        solution=None,
        iterations=0,
        sweeps=0,
        initial_residual=None,
        final_residual=None,
        residual_history=(),
        failure_code="NONFINITE_INITIAL_RESIDUAL",
    )


def _fallo_intermedio() -> SolverResult:
    return replace(
        _resultado(),
        status=SolverStatus.NUMERICAL_FAILURE,
        solution=None,
        iterations=1,
        sweeps=1,
        final_residual=1.2,
        residual_history=(1.0, 1.2),
        failure_code="NONFINITE_RESIDUAL",
        failed_at_sweep=2,
    )


@pytest.mark.parametrize("result", [_resultado(), _maximo(), _fallo_inicial(), _fallo_intermedio()])
def test_diagnostico_preserva_todos_los_campos_publicos(result: SolverResult) -> None:
    dto = a_dto_solver(result)
    payload = json.loads(dto.model_dump_json())
    assert set(payload) == {
        "method",
        "status",
        "iterations",
        "sweeps",
        "initial_residual",
        "final_residual",
        "residual_history",
        "elapsed_seconds",
        "omega_used",
        "rtol",
        "atol",
        "max_iterations",
        "stopping_threshold",
        "initialization",
        "failure_code",
        "failed_at_sweep",
    }
    for name in payload:
        expected = getattr(result, name)
        if name == "residual_history":
            expected = list(expected)
        assert payload[name] == expected
    assert SolverDiagnosticDTO.model_validate_json(dto.model_dump_json()) == dto
    assert "solution" not in SolverDiagnosticDTO.model_json_schema()["properties"]


def test_convergencia_inicial_preserva_residuo_cero() -> None:
    result = replace(
        _resultado(),
        iterations=0,
        sweeps=0,
        initial_residual=0.0,
        final_residual=0.0,
        residual_history=(0.0,),
        stopping_threshold=1e-10,
    )
    dto = a_dto_solver(result)
    assert dto.residual_history == (0.0,)
    assert dto.sweeps == 0
    assert dto.final_residual == 0.0


@pytest.mark.parametrize(
    "changes",
    [
        {"method": "jacobi"},
        {"status": "SUCCESS"},
        {"iterations": True},
        {"sweeps": -1},
        {"sweeps": 1},
        {"max_iterations": 1},
        {"initial_residual": None},
        {"initial_residual": 2.0},
        {"final_residual": None},
        {"residual_history": [1.0, 1e-7]},
        {"residual_history": [1.0, 1.2, 1e-8]},
        {"residual_history": [1.0, -1.0, 1e-7]},
        {"residual_history": [1.0, float("nan"), 1e-7]},
        {"elapsed_seconds": float("inf")},
        {"omega_used": 2.0},
        {"rtol": 0.0, "atol": 0.0},
        {"stopping_threshold": 0.0},
        {"stopping_threshold": 1e-8},
        {"initialization": "random"},
        {"failure_code": "NONFINITE_RESIDUAL"},
        {"failed_at_sweep": 2},
        {"solution": [0.25, 0.75]},
        {"status": "MAX_ITERATIONS"},
        {"status": "NUMERICAL_FAILURE"},
    ],
)
def test_diagnostico_rechaza_campos_invalidos(changes: dict[str, object]) -> None:
    payload = a_dto_solver(_resultado()).model_dump(mode="json")
    payload.update(changes)
    with pytest.raises(ValidationError):
        SolverDiagnosticDTO.model_validate_json(json.dumps(payload))


@pytest.mark.parametrize(
    "changes",
    [
        {"failure_code": None},
        {"failure_code": "unexpected detail: local/path"},
        {"failed_at_sweep": 1},
        {"failed_at_sweep": 3},
        {"failed_at_sweep": None},
        {"stopping_threshold": 1.2},
    ],
)
def test_fallo_intermedio_incoherente(changes: dict[str, object]) -> None:
    payload = a_dto_solver(_fallo_intermedio()).model_dump(mode="json")
    payload.update(changes)
    with pytest.raises(ValidationError):
        SolverDiagnosticDTO.model_validate_json(json.dumps(payload))


def test_fallo_inicial_no_inventa_residuos() -> None:
    dto = a_dto_solver(_fallo_inicial())
    assert dto.residual_history == ()
    assert dto.initial_residual is None
    assert dto.final_residual is None
    assert dto.failed_at_sweep is None


def test_maximo_exige_agotar_iteraciones() -> None:
    payload = a_dto_solver(_maximo()).model_dump(mode="json")
    payload["max_iterations"] = 3
    with pytest.raises(ValidationError):
        SolverDiagnosticDTO.model_validate_json(json.dumps(payload))


@pytest.mark.parametrize("via", ["dominio", "dto"])
@pytest.mark.parametrize(
    ("base", "changes", "message"),
    [
        pytest.param(_resultado(), {"atol": 1e-3}, "umbral efectivo", id="tau-menor-atol"),
        pytest.param(
            _resultado(),
            {"rtol": 0.0, "atol": 1e-4, "stopping_threshold": 1e-3},
            "umbral efectivo",
            id="rtol-cero-tau-inflado",
        ),
        pytest.param(
            _resultado(),
            {"stopping_threshold": 1e-2},
            "umbral efectivo",
            id="zero-tau-inflado",
        ),
        pytest.param(
            _resultado(),
            {
                "stopping_threshold": 1e-8,
                "final_residual": 0.0,
                "residual_history": (1.0, 1.2, 0.0),
            },
            "umbral efectivo",
            id="zero-tau-reducido",
        ),
        pytest.param(_fallo_inicial(), {"atol": 1e-3}, "umbral efectivo", id="fallo-inicial-tau"),
        pytest.param(
            _resultado(),
            {
                "initial_residual": 1e-7,
                "residual_history": (1e-7, 1.2, 1e-7),
                "rtol": 0.0,
                "atol": 1e-6,
            },
            "otro barrido",
            id="convergencia-inicial-ignorada",
        ),
        pytest.param(
            _resultado(),
            {"residual_history": (1.0, 1e-7, 1e-7)},
            "otro barrido",
            id="convergencia-intermedia-ignorada",
        ),
        pytest.param(
            _resultado(),
            {"residual_history": (1.0, 1e-6, 1e-7)},
            "otro barrido",
            id="igualdad-umbral-ignorada",
        ),
        pytest.param(
            _maximo(),
            {"residual_history": (1.0, 1e-7, 0.1)},
            "otro barrido",
            id="maximo-tras-convergencia",
        ),
        pytest.param(
            _fallo_intermedio(),
            {
                "iterations": 2,
                "sweeps": 2,
                "residual_history": (1.0, 1e-7, 1.2),
                "max_iterations": 3,
                "failed_at_sweep": 3,
            },
            "otro barrido",
            id="fallo-tras-convergencia",
        ),
    ],
)
def test_aud02_rechaza_parada_incoherente(
    via: str, base: SolverResult, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        if via == "dominio":
            replace(base, **changes)
        else:
            payload = a_dto_solver(base).model_dump(mode="json")
            payload.update(changes)
            SolverDiagnosticDTO.model_validate_json(json.dumps(payload), strict=True)


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"rtol": 0.0, "atol": 1e-4, "stopping_threshold": 1e-4}, id="solo-atol"),
        pytest.param({"atol": 0.0}, id="solo-rtol"),
        pytest.param({"initialization": "provided", "stopping_threshold": 1e-5}, id="x0-provided"),
        pytest.param(
            {"final_residual": 1e-6, "residual_history": (1.0, 1.2, 1e-6)},
            id="ultimo-barrido-igual-tau",
        ),
    ],
)
def test_aud02_conserva_diagnosticos_validos(changes: dict[str, object]) -> None:
    result = replace(_resultado(), **changes)
    dto = a_dto_solver(result)
    assert SolverDiagnosticDTO.model_validate_json(dto.model_dump_json(), strict=True) == dto
    assert dto.residual_history == result.residual_history
