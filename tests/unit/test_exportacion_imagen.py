"""Coordinacion de PNG con datos sinteticos; no acredita el render de Servicios."""

import json
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from typing import Any

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from capa_2_control.api.dto_exportacion import parsear_exportacion_imagen_acotada
from capa_2_control.casos_uso.exportacion import (
    ProcessedExportOperations,
    SolicitudExportacionImagen,
    exportar_resultado_imagen,
)
from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import DecodedData, PreviewData
from contratos.exportacion import ProcessedImageExportData
from contratos.fallos_segmentacion import (
    ExportLimitError,
    ExportUnavailableError,
    InvalidResultError,
)
from contratos.geometria import InputGeometry, InputMode
from contratos.servicios import ExportResult
from tests.unit.test_dto_snapshot import _array, _payload

_CONTENT = b"synthetic original for PNG"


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


def _request(mode: str = "2d", k: int | None = None) -> dict[str, Any]:
    snapshot = _payload(mode)
    snapshot["input_id"] = sha256(_CONTENT).hexdigest()
    payload = {"contract_version": "2", "export_kind": "processed_png", "snapshot": snapshot}
    if k is not None:
        payload["slice_index"] = k
    return payload


def _parse(payload: dict[str, Any], limits: ResourceLimits) -> SolicitudExportacionImagen:
    return parsear_exportacion_imagen_acotada(
        json.dumps(payload).encode(), limits=limits, geometry_atol_mm=0.0
    )


class TranslationDouble:
    def __init__(self, geometry: InputGeometry, calls: list[str], fault: str = "") -> None:
        self.geometry = geometry
        self.calls = calls
        self.fault = fault
        self.view = np.arange(np.prod(geometry.work_shape), dtype=np.uint8).reshape(
            geometry.work_shape
        )

    def leer_datos(self, content: bytes, mode: InputMode, *, limits: DataReadLimits) -> DecodedData:
        self.calls.append("leer")
        if self.fault == "read":
            raise DataReadError(DataReadCode.INVALID_IMAGE)
        geometry = self.geometry
        if self.fault == "geometry":
            geometry = replace(geometry, source_format="other")
        return DecodedData(geometry, self.view, sha256(content).hexdigest())

    def previsualizar(self, data: DecodedData) -> PreviewData:
        self.calls.append("preview")
        return PreviewData(
            data.geometry,
            self.view,
            0.0,
            255.0,
            data.source_digest,
            "other" if self.fault == "version" else "fixture-v1",
        )


def _png(width: int, height: int) -> bytes:
    # Fixture valida de transporte, no simulacion de superposicion real.
    buffer = BytesIO()
    Image.new("RGB", (width, height)).save(buffer, format="PNG")
    return buffer.getvalue()


class ServiceDouble:
    def __init__(self, calls: list[str], fault: str = "") -> None:
        self.calls = calls
        self.fault = fault
        self.data: ProcessedImageExportData | None = None
        self.max_bytes: int | None = None
        self.result: ExportResult | None = None

    def exportar_imagen(self, data: ProcessedImageExportData, *, max_bytes: int) -> ExportResult:
        self.calls.append("export")
        self.data, self.max_bytes = data, max_bytes
        if self.fault == "limit":
            raise ExportLimitError("limite")
        if self.fault == "unavailable":
            raise ExportUnavailableError("no disponible")
        height, width = data.view.shape
        content = _png(width, height)
        filename = data.filename
        media = "image/png"
        if self.fault == "media":
            media = "text/csv"
        elif self.fault == "name":
            filename = "wrong.png"
        elif self.fault == "signature":
            content = b"not PNG"
        elif self.fault == "truncated":
            content = content[:-12]
        elif self.fault == "size":
            content = _png(width + 1, height)
        self.result = ExportResult(filename, media, content)
        return self.result


def _operations(request: SolicitudExportacionImagen, *, fault: str = "", read_fault: str = ""):
    calls: list[str] = []
    translation = TranslationDouble(request.identity.geometry, calls, read_fault)
    services = ServiceDouble(calls, fault)
    return (
        ProcessedExportOperations(translation=translation, services=services),
        translation,
        services,
    )


@pytest.mark.parametrize(("mode", "k"), [("2d", None), ("3d", 1), ("3d", 2), ("3d", 3)])
def test_exporta_plano_y_roi_correctos(mode: str, k: int | None, limits: ResourceLimits) -> None:
    request = _parse(_request(mode, k), limits)
    operations, translation, services = _operations(request)
    mask_before = request.mask.copy()
    view_before = translation.view.copy()
    result = exportar_resultado_imagen(_CONTENT, request, limits, operations)
    assert result is services.result
    assert services.calls == ["leer", "preview", "export"]
    assert services.max_bytes == limits.max_response_bytes
    data = services.data
    assert data is not None
    assert data.run_id == request.run_id
    assert data.slice_index == k and data.mode == InputMode(mode)
    assert data.preparation_version == "fixture-v1"
    assert not data.view.flags.writeable and not data.mask.flags.writeable
    if k is None:
        np.testing.assert_array_equal(data.view, view_before)
        np.testing.assert_array_equal(data.mask, mask_before)
        np.testing.assert_array_equal(data.boundary_mask, request.boundary_mask)
        assert data.boundary_mask is not None and not data.boundary_mask.flags.writeable
        assert data.origin_xy == (1, 1)
        assert result.filename == f"segmentation-{request.run_id}.png"
    else:
        np.testing.assert_array_equal(data.view, view_before[:, :, k].T)
        np.testing.assert_array_equal(data.mask, mask_before[:, :, k - 1].T)
        assert data.origin_xy == (1, 2) and data.boundary_mask is None
        assert result.filename == f"segmentation-{request.run_id}-k{k}.png"
        assert data.view.shape == (5, 4)
        assert bool(data.mask[-1, -1]) == (k == 3)
    np.testing.assert_array_equal(request.mask, mask_before)
    np.testing.assert_array_equal(translation.view, view_before)
    with Image.open(BytesIO(result.content)) as image:
        assert image.size == (data.view.shape[1], data.view.shape[0])
        image.verify()


@pytest.mark.parametrize("k", [None, 0, 4, 5, 6, 100])
def test_rechaza_corte_3d_fuera_roi(k: int | None, limits: ResourceLimits) -> None:
    with pytest.raises(ExportUnavailableError):
        _parse(_request("3d", k), limits)


@pytest.mark.parametrize("k", [-1, True, 1.5, "1"])
def test_rechaza_tipo_o_indice_invalido(k: Any, limits: ResourceLimits) -> None:
    payload = _request("3d")
    payload["slice_index"] = k
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_rechaza_indice_2d(limits: ResourceLimits) -> None:
    with pytest.raises(ExportUnavailableError):
        _parse(_request("2d", 0), limits)


@pytest.mark.parametrize("status", ["MAX_ITERATIONS", "NUMERICAL_FAILURE", "FAILED", "OMITTED"])
def test_rechaza_ejecucion_sin_mascara(status: str, limits: ResourceLimits) -> None:
    payload = _request()
    snapshot = payload["snapshot"]
    snapshot["reconstruction"].update(mask=None, boundary_mask=None)
    if status == "FAILED":
        snapshot["reconstruction"].update(status="FAILED", touches_boundary=None)
    elif status != "OMITTED":
        solver = snapshot["solver"]
        if status == "MAX_ITERATIONS":
            solver.update(
                status=status,
                iterations=3,
                sweeps=3,
                residual_history=[1.0] * 4,
                final_residual=1.0,
            )
        else:
            solver.update(
                status=status,
                iterations=0,
                sweeps=0,
                initial_residual=None,
                final_residual=None,
                residual_history=[],
                failure_code="FIXTURE_FAILURE",
            )
        snapshot["reconstruction"].update(status="NOT_RUN", touches_boundary=None)
    with pytest.raises(InvalidResultError):
        _parse(payload, limits)


@pytest.mark.parametrize(
    ("field", "value"),
    [("contract_version", "1"), ("export_kind", "numeric_csv"), ("metrics", {})],
)
def test_rechaza_solicitud_incompatible(field: str, value: Any, limits: ResourceLimits) -> None:
    payload = _request()
    payload[field] = value
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_limite_json_antes_parseo(limits: ResourceLimits) -> None:
    with pytest.raises(ResourceLimitError) as caught:
        parsear_exportacion_imagen_acotada(
            b"invalid", limits=replace(limits, max_json_bytes=1), geometry_atol_mm=0.0
        )
    assert caught.value.code == ResourceCode.PAYLOAD_LIMIT


@pytest.mark.parametrize(
    ("fault", "error", "calls"),
    [
        ("hash", InputMismatchError, []),
        ("geometry", InputMismatchError, ["leer"]),
        ("version", InputMismatchError, ["leer", "preview"]),
        ("read", DataReadError, ["leer"]),
    ],
)
def test_no_exporta_origen_invalido(fault, error, calls, limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, _, services = _operations(request, read_fault=fault)
    content = _CONTENT + b"!" if fault == "hash" else _CONTENT
    with pytest.raises(error):
        exportar_resultado_imagen(content, request, limits, operations)
    assert services.calls == calls


@pytest.mark.parametrize(
    ("field", "code"),
    [
        ("max_file_bytes", ResourceCode.FILE_TOO_LARGE),
        ("max_array_bytes", ResourceCode.PAYLOAD_LIMIT),
        ("max_decompressed_bytes", ResourceCode.DECOMPRESSED_LIMIT),
    ],
)
def test_limites_impiden_servicio(field: str, code: ResourceCode, limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, _, services = _operations(request)
    with pytest.raises(ResourceLimitError) as caught:
        exportar_resultado_imagen(_CONTENT, request, replace(limits, **{field: 1}), operations)
    assert caught.value.code == code
    assert "export" not in services.calls


@pytest.mark.parametrize("fault", ["media", "name", "signature", "truncated", "size"])
def test_rechaza_salida_incompatible(fault: str, limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, _, _ = _operations(request, fault=fault)
    with pytest.raises(RuntimeError, match="PNG"):
        exportar_resultado_imagen(_CONTENT, request, limits, operations)


def test_limite_generacion_y_respuesta(limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    for fault in ("limit", ""):
        operations, _, services = _operations(request, fault=fault)
        with pytest.raises(ResourceLimitError) as caught:
            exportar_resultado_imagen(
                _CONTENT, request, replace(limits, max_response_bytes=1), operations
            )
        assert caught.value.code == ResourceCode.PAYLOAD_LIMIT
        assert services.max_bytes == 1


def test_conserva_error_previsto_servicio(limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, _, _ = _operations(request, fault="unavailable")
    with pytest.raises(ExportUnavailableError):
        exportar_resultado_imagen(_CONTENT, request, limits, operations)


def test_roi_3d_no_cuadrada_con_patron_asimetrico(limits: ResourceLimits) -> None:
    payload = _request("3d", 2)
    snapshot = payload["snapshot"]
    snapshot["roi"]["j_max"] = 5
    local = np.zeros((2, 3, 3), dtype=np.uint8)
    local[1, 1, 2] = 1  # semilla foreground global (2,3,3)
    local[0, 2, 1] = 1  # voxel asimetrico del corte k=2
    snapshot["reconstruction"]["mask"] = _array(list(local.shape), local.tobytes())
    request = _parse(payload, limits)
    operations, _, services = _operations(request)
    exportar_resultado_imagen(_CONTENT, request, limits, operations)
    assert services.data is not None
    assert services.data.mask.shape == (3, 2)
    np.testing.assert_array_equal(
        services.data.mask, np.array([[False, False], [False, False], [True, False]])
    )
    assert services.data.origin_xy == (1, 2)


@pytest.mark.parametrize(
    "field,value",
    [
        ("view", np.zeros((4, 5), dtype=np.float64)),
        ("mask", np.zeros((2, 3), dtype=np.uint8)),
        ("origin_xy", (4, 3)),
        ("origin_xy", (-1, 0)),
        ("boundary_mask", None),
        ("slice_index", 0),
        ("mode", "2d"),
    ],
)
def test_contrato_servicio_rechaza_planos_invalidos(
    field: str, value: Any, limits: ResourceLimits
) -> None:
    request = _parse(_request(), limits)
    operations, _, services = _operations(request)
    exportar_resultado_imagen(_CONTENT, request, limits, operations)
    assert services.data is not None
    with pytest.raises(ValueError):
        replace(services.data, **{field: value})
