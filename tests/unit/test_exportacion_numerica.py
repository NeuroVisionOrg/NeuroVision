"""Coordinacion de CSV con snapshots sinteticos y un doble de Servicios."""

import json
from dataclasses import replace
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from capa_2_control.api.dto_exportacion import parsear_exportacion_numerica_acotada
from capa_2_control.casos_uso.exportacion import exportar_resultado_numerico
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.exportacion import NumericExportData
from contratos.fallos_segmentacion import (
    ExportLimitError,
    ExportUnavailableError,
    InvalidResultError,
)
from contratos.geometria import InputMode
from contratos.imagen import ROISelection, SeedSelection
from contratos.resultados import SolverStatus
from contratos.servicios import ExportResult
from contratos.volumen import ROI3DSelection, Seed3DSelection
from tests.unit.test_dto_snapshot import _payload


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


def _request(mode: str = "2d") -> dict[str, Any]:
    return {"contract_version": "2", "export_kind": "numeric_csv", "snapshot": _payload(mode)}


def _parse(payload: dict[str, Any], budgets: ResourceLimits) -> NumericExportData:
    return parsear_exportacion_numerica_acotada(
        json.dumps(payload).encode(), limits=budgets, geometry_atol_mm=0.0
    )


def _omit_mask(payload: dict[str, Any]) -> None:
    payload["snapshot"]["reconstruction"].update(mask=None, boundary_mask=None)


def _metrics(payload: dict[str, Any]) -> dict[str, Any]:
    snapshot = payload["snapshot"]
    mode = snapshot["geometry"]["mode"]
    return {
        "contract_version": "2",
        "run_id": snapshot["run_id"],
        "mode": mode,
        "reference_id": "c" * 64,
        "reference_policy": "BRISC_BIN_128" if mode == "2d" else "ITKSNAP_LABEL_2",
        "domain": "roi",
        "foreground_count": 1,
        "reference_count": 2,
        "true_positives": 1,
        "false_positives": 0,
        "false_negatives": 1,
        "dice": 2 / 3,
        "iou": 0.5,
        "volume_mm3": None,
    }


def _failure(payload: dict[str, Any], status: str) -> None:
    solver = payload["snapshot"]["solver"]
    if status == "MAX_ITERATIONS":
        solver.update(
            status=status, iterations=3, sweeps=3, residual_history=[1.0] * 4, final_residual=1.0
        )
    elif status == "NUMERICAL_FAILURE":
        solver.update(
            status=status,
            iterations=0,
            sweeps=0,
            initial_residual=None,
            final_residual=None,
            residual_history=[],
            failure_code="FIXTURE_FAILURE",
        )
    else:
        solver.update(
            status="NUMERICAL_FAILURE",
            iterations=0,
            sweeps=0,
            residual_history=[1.0],
            final_residual=1.0,
            failure_code="FIXTURE_FAILURE",
            failed_at_sweep=1,
        )
    payload["snapshot"]["reconstruction"].update(
        status="NOT_RUN", mask=None, boundary_mask=None, touches_boundary=None
    )


class ExportDouble:
    def __init__(self, result: ExportResult | None = None, fault: str = "") -> None:
        self.result = (
            result
            if result is not None
            else ExportResult("fixture.csv", "text/csv", b"iteration,residual\n0,1\n1,0\n")
        )
        self.fault = fault
        self.calls = 0
        self.data: NumericExportData | None = None
        self.max_bytes: int | None = None

    def exportar_numerico(self, data: NumericExportData, *, max_bytes: int) -> ExportResult:
        self.calls += 1
        self.data = data
        self.max_bytes = max_bytes
        if self.fault == "unavailable":
            raise ExportUnavailableError("no disponible")
        if self.fault == "limit":
            raise ExportLimitError("presupuesto agotado")
        if self.fault == "internal":
            raise RuntimeError("fallo interno")
        return self.result


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("omit_mask", [True, False])
def test_exportacion_convergente(mode: str, omit_mask: bool, limits: ResourceLimits) -> None:
    payload = _request(mode)
    if omit_mask:
        _omit_mask(payload)
    data = _parse(payload, limits)
    assert str(data.run_id) == payload["snapshot"]["run_id"]
    assert data.system_id == "b" * 64
    assert data.mode == InputMode(mode)
    assert data.preparation_version == "fixture-v1"
    assert data.connectivity == (4 if mode == "2d" else 6)
    assert data.model.beta == 2.0 and data.model.threshold == 0.5
    assert data.normalization.minimum == 0.0 and data.normalization.maximum == 1.0
    assert data.probability_atol == 0.0
    assert data.reconstruction_status == "OK"
    if mode == "2d":
        assert isinstance(data.selection[0], ROISelection)
        assert isinstance(data.selection[1], SeedSelection)
    else:
        assert isinstance(data.selection[0], ROI3DSelection)
        assert isinstance(data.selection[1], Seed3DSelection)
    assert data.diagnostic.status == SolverStatus.CONVERGED
    assert data.diagnostic.residual_history == (1.0, 0.0)
    assert data.diagnostic.omega_used == 1.1
    assert data.diagnostic.elapsed_seconds == 0.01
    assert data.diagnostic.failed_at_sweep is None
    assert data.metrics is None
    assert not hasattr(data, "mask")
    assert not hasattr(data.diagnostic, "solution")
    service = ExportDouble()
    result = exportar_resultado_numerico(data, limits, service)
    assert result is service.result
    assert service.data is data and service.calls == 1
    assert service.max_bytes == limits.max_response_bytes


@pytest.mark.parametrize("status", ["MAX_ITERATIONS", "NUMERICAL_FAILURE", "FAILED_SWEEP"])
def test_exportacion_diagnostico_de_fallo(status: str, limits: ResourceLimits) -> None:
    payload = _request()
    _failure(payload, status)
    data = _parse(payload, limits)
    diagnostic = data.diagnostic
    assert diagnostic.status.value == payload["snapshot"]["solver"]["status"]
    assert diagnostic.residual_history == tuple(payload["snapshot"]["solver"]["residual_history"])
    assert diagnostic.final_residual == payload["snapshot"]["solver"]["final_residual"]
    assert diagnostic.failure_code == payload["snapshot"]["solver"]["failure_code"]
    assert diagnostic.failed_at_sweep == payload["snapshot"]["solver"]["failed_at_sweep"]
    assert data.reconstruction_status == "NOT_RUN"
    service = ExportDouble()
    assert exportar_resultado_numerico(data, limits, service) is service.result


def test_exportacion_reconstruccion_fallida(limits: ResourceLimits) -> None:
    payload = _request()
    payload["snapshot"]["reconstruction"].update(
        status="FAILED", mask=None, boundary_mask=None, touches_boundary=None
    )
    data = _parse(payload, limits)
    assert data.diagnostic.status == SolverStatus.CONVERGED
    assert data.reconstruction_status == "FAILED"


@pytest.mark.parametrize("mode", ["2d", "3d"])
@pytest.mark.parametrize("omit_mask", [True, False])
def test_exportacion_con_metricas(mode: str, omit_mask: bool, limits: ResourceLimits) -> None:
    payload = _request(mode)
    if omit_mask:
        _omit_mask(payload)
    payload["metrics"] = _metrics(payload)
    data = _parse(payload, limits)
    assert data.metrics is not None
    assert data.metrics.reference_id == "c" * 64
    assert data.metrics.mode == InputMode(mode)
    assert data.metrics.dice == pytest.approx(2 / 3)
    assert data.metrics.iou == 0.5


@pytest.mark.parametrize(
    "field,value",
    [
        ("run_id", str(uuid4())),
        ("mode", "3d"),
        ("domain", "full"),
        ("reference_id", "bad"),
        ("reference_policy", "ITKSNAP_LABEL_2"),
        ("dice", 1.0),
        ("foreground_count", 2),
        ("volume_mm3", 2.0),
    ],
)
def test_rechaza_metricas_incompatibles(field: str, value: Any, limits: ResourceLimits) -> None:
    payload = _request()
    payload["metrics"] = _metrics(payload)
    payload["metrics"][field] = value
    with pytest.raises((ValidationError, InvalidResultError)):
        _parse(payload, limits)


@pytest.mark.parametrize(
    "status", ["MAX_ITERATIONS", "NUMERICAL_FAILURE", "FAILED_SWEEP", "FAILED"]
)
def test_rechaza_metricas_de_fallo(status: str, limits: ResourceLimits) -> None:
    payload = _request()
    payload["metrics"] = _metrics(payload)
    if status == "FAILED":
        payload["snapshot"]["reconstruction"].update(
            status=status, mask=None, boundary_mask=None, touches_boundary=None
        )
    else:
        _failure(payload, status)
    with pytest.raises(InvalidResultError, match="metricas incompatibles"):
        _parse(payload, limits)


def test_rechaza_union_fuera_roi_sin_mascara(limits: ResourceLimits) -> None:
    payload = _request()
    _omit_mask(payload)
    metrics = _metrics(payload)
    metrics.update(reference_count=7, false_negatives=6, dice=0.25, iou=1 / 7)
    payload["metrics"] = metrics
    with pytest.raises(InvalidResultError, match="exceden la ROI"):
        _parse(payload, limits)


def test_rechaza_conteo_distinto_de_mascara(limits: ResourceLimits) -> None:
    payload = _request()
    metrics = _metrics(payload)
    metrics.update(foreground_count=2, false_positives=1, dice=0.5, iou=1 / 3)
    payload["metrics"] = metrics
    with pytest.raises(InvalidResultError, match="incompatible con mascara"):
        _parse(payload, limits)


@pytest.mark.parametrize(
    "field,value",
    [
        ("contract_version", "1"),
        ("export_kind", "processed_png"),
        ("image", "not allowed"),
        ("slice_index", 0),
        ("reference", "not allowed"),
    ],
)
def test_rechaza_solicitud_invalida(field: str, value: Any, limits: ResourceLimits) -> None:
    payload = _request()
    payload[field] = value
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_limite_json_antes_parseo(limits: ResourceLimits) -> None:
    with pytest.raises(ResourceLimitError) as exc:
        parsear_exportacion_numerica_acotada(
            b"not json", limits=replace(limits, max_json_bytes=1), geometry_atol_mm=0.0
        )
    assert exc.value.code == ResourceCode.PAYLOAD_LIMIT


def test_limite_iteraciones_antes_servicio(limits: ResourceLimits) -> None:
    data = _parse(_request(), limits)
    service = ExportDouble()
    with pytest.raises(ResourceLimitError) as exc:
        exportar_resultado_numerico(data, replace(limits, max_iterations=1), service)
    assert exc.value.code == ResourceCode.INVALID_SOLVER_CONFIG
    assert service.calls == 0


def test_limite_respuesta(limits: ResourceLimits) -> None:
    data = _parse(_request(), limits)
    service = ExportDouble()
    with pytest.raises(ResourceLimitError) as exc:
        exportar_resultado_numerico(data, replace(limits, max_response_bytes=1), service)
    assert exc.value.code == ResourceCode.PAYLOAD_LIMIT
    assert service.calls == 1 and service.max_bytes == 1


@pytest.mark.parametrize(
    "filename,media_type,content",
    [
        ("fixture.png", "text/csv", b"a,b\n"),
        ("fixture.csv", "image/png", b"a,b\n"),
        ("fixture.csv", "text/csv", b"\xff"),
    ],
)
def test_rechaza_salida_incompatible(
    filename: str, media_type: str, content: bytes, limits: ResourceLimits
) -> None:
    data = _parse(_request(), limits)
    service = ExportDouble(ExportResult(filename, media_type, content))
    with pytest.raises(RuntimeError, match="Servicios devolvio"):
        exportar_resultado_numerico(data, limits, service)


@pytest.mark.parametrize(
    "fault,error",
    [
        ("unavailable", ExportUnavailableError),
        ("internal", RuntimeError),
    ],
)
def test_preserva_error_servicio(
    fault: str, error: type[Exception], limits: ResourceLimits
) -> None:
    data = _parse(_request(), limits)
    with pytest.raises(error):
        exportar_resultado_numerico(data, limits, ExportDouble(fault=fault))


@pytest.mark.parametrize("count", [0, 6])
def test_rechaza_conteos_incompatibles_con_semillas(count: int, limits: ResourceLimits) -> None:
    payload = _request()
    _omit_mask(payload)
    metrics = _metrics(payload)
    metrics.update(
        foreground_count=count,
        reference_count=0,
        true_positives=0,
        false_positives=count,
        false_negatives=0,
        dice=0.0 if count else None,
        iou=0.0 if count else None,
    )
    payload["metrics"] = metrics
    with pytest.raises(InvalidResultError, match="incompatible con semillas"):
        _parse(payload, limits)


def test_rechaza_tipo_de_salida_invalido(limits: ResourceLimits) -> None:
    class WrongExport:
        def exportar_numerico(self, data: NumericExportData, *, max_bytes: int) -> object:
            return b"invalid contract"

    data = _parse(_request(), limits)
    with pytest.raises(RuntimeError, match="contrato de exportacion invalido"):
        exportar_resultado_numerico(data, limits, WrongExport())


def test_presupuesto_del_generador_se_mapea_a_payload_limit(limits: ResourceLimits) -> None:
    data = _parse(_request(), limits)
    with pytest.raises(ResourceLimitError) as exc:
        exportar_resultado_numerico(data, limits, ExportDouble(fault="limit"))
    assert exc.value.code == ResourceCode.PAYLOAD_LIMIT


def test_preserva_bytes_utf8_y_acepta_limite_exacto(limits: ResourceLimits) -> None:
    data = _parse(_request(), limits)
    content = "iteración,residuo\r\n0,1\r\n1,0\r\n".encode()
    output = ExportResult("fixture.csv", "text/csv", content)
    result = exportar_resultado_numerico(
        data, replace(limits, max_response_bytes=len(content)), ExportDouble(output)
    )
    assert result is output and result.content == content
