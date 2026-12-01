"""Evaluacion coordinada y transporte de metricas mediante dobles sinteticos."""

import json
from dataclasses import replace
from hashlib import sha256
from typing import Any
from uuid import uuid4

import numpy as np
import pytest
from numpy.typing import NDArray
from pydantic import ValidationError

from capa_2_control.api.dto_evaluacion import (
    EvaluationRequest,
    MetricsDTO,
    a_dto_metricas,
    parsear_evaluacion_acotada,
    serializar_metricas_acotadas,
)
from capa_2_control.casos_uso.evaluacion import (
    EvaluationOperations,
    ResultadoEvaluacion,
    SolicitudEvaluacion,
    evaluar_resultado,
)
from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import AlignedReference, ReferencePolicy
from contratos.fallos_segmentacion import InvalidReferenceError, InvalidResultError
from contratos.geometria import InputGeometry, InputMode
from contratos.imagen import ROISelection
from contratos.reconstruccion import ROI, forma_roi
from contratos.servicios import MetricsResult
from tests.unit.test_dto_snapshot import _payload
from tests.unit.test_revalidacion_resultados import PreviewDouble

_IMAGE = b"original synthetic fixture"
_REFERENCE = b"reference synthetic fixture"
_INPUT_ID = sha256(_IMAGE).hexdigest()
_REFERENCE_ID = sha256(_REFERENCE).hexdigest()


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
    snapshot = _payload(mode)
    snapshot["input_id"] = _INPUT_ID
    return {
        "contract_version": "2",
        "snapshot": snapshot,
        "reference_policy": "BRISC_BIN_128" if mode == "2d" else "ITKSNAP_LABEL_2",
        "association": {
            "input_id": _INPUT_ID,
            "reference_id": _REFERENCE_ID,
            "evidence": "manifest",
            "confirmed": True,
            "authorized_use": True,
        },
    }


def _parse(payload: dict[str, Any], limits: ResourceLimits) -> SolicitudEvaluacion:
    return parsear_evaluacion_acotada(
        json.dumps(payload).encode(), limits=limits, geometry_atol_mm=0.0
    )


class ReferenceDouble(PreviewDouble):
    def __init__(self, request: SolicitudEvaluacion, fault: str = "") -> None:
        super().__init__(request.result.identity.geometry, fault)
        self.ref_limits: DataReadLimits | None = None
        self.aligned: AlignedReference | None = None

    def preparar_referencia(
        self,
        reference_content: bytes,
        data_geometry: InputGeometry,
        roi: ROI,
        reference_policy: ReferencePolicy,
        *,
        limits: DataReadLimits,
    ) -> AlignedReference:
        self.calls.append("reference")
        self.ref_limits = limits
        assert reference_content == _REFERENCE
        assert self.data is not None and data_geometry is self.data.geometry
        if self.fault == "invalid_reference":
            raise InvalidReferenceError("semantica de referencia incompatible")
        if self.fault == "ref_limit":
            raise DataReadError(DataReadCode.DECOMPRESSED_LIMIT)
        mask = np.zeros(forma_roi(data_geometry, roi), dtype=np.bool_)
        mask.flat[-2:] = True
        if self.fault == "geometry":
            data_geometry = replace(data_geometry, source_format="other")
        if self.fault == "roi":
            if isinstance(roi, ROISelection):
                roi = replace(roi, x_min=roi.x_min - 1, x_max=roi.x_max - 1)
            else:
                roi = replace(roi, i_min=roi.i_min - 1, i_max=roi.i_max - 1)
        self.aligned = AlignedReference(
            data_geometry,
            roi,
            mask,
            "0" * 64 if self.fault == "identity" else _REFERENCE_ID,
            reference_policy,
        )
        return self.aligned


class MetricsDouble:
    def __init__(self, translation: ReferenceDouble, fault: str = "") -> None:
        self.translation = translation
        self.fault = fault
        self.calls = 0
        self.mask: NDArray[np.bool_] | None = None

    def calcular_metricas(
        self, mask: NDArray[np.bool_], reference: AlignedReference
    ) -> MetricsResult:
        self.calls += 1
        self.mask = mask
        assert reference is self.translation.aligned
        if self.fault == "exception":
            raise RuntimeError("error interno del servicio")
        # Respuestas de prueba prefijadas; este doble no implementa Dice/IoU.
        metrics = MetricsResult(
            mode=reference.geometry.mode,
            reference_id=reference.reference_id,
            reference_policy=reference.reference_policy,
            foreground_count=1,
            reference_count=2,
            true_positives=1,
            false_positives=0,
            false_negatives=1,
            dice=2 / 3,
            iou=0.5,
        )
        if self.fault == "identity":
            return replace(metrics, reference_id="0" * 64)
        if self.fault == "mode":
            return replace(
                metrics, mode=InputMode.THREE_D, reference_policy=ReferencePolicy.ITKSNAP_LABEL_2
            )
        if self.fault == "counts":
            return replace(metrics, reference_count=1, false_negatives=0, dice=1.0, iou=1.0)
        if self.fault == "union":
            return replace(
                metrics,
                foreground_count=5,
                reference_count=2,
                true_positives=0,
                false_positives=5,
                false_negatives=2,
                dice=0.0,
                iou=0.0,
            )
        return metrics


def _operations(
    request: SolicitudEvaluacion, *, translation_fault: str = "", service_fault: str = ""
) -> tuple[EvaluationOperations, ReferenceDouble, MetricsDouble]:
    translation = ReferenceDouble(request, translation_fault)
    services = MetricsDouble(translation, service_fault)
    return EvaluationOperations(translation=translation, services=services), translation, services


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_evaluacion_del_snapshot_sin_solver(mode: str, limits: ResourceLimits) -> None:
    request = _parse(_request(mode), limits)
    operations, translation, service = _operations(request)
    before = request.result.mask.copy()
    result = evaluar_resultado(_IMAGE, _REFERENCE, request, limits, operations)
    assert translation.calls == ["leer", "preview", "reference"]
    assert service.calls == 1 and service.mask is request.result.mask
    assert not request.result.mask.flags.writeable
    np.testing.assert_array_equal(request.result.mask, before)
    assert (
        translation.ref_limits
        == translation.read_limits
        == DataReadLimits(
            max_decompressed_bytes=limits.max_decompressed_bytes,
            max_axis_length=limits.max_axis_length,
            max_domain_elements=limits.max_domain_elements,
        )
    )
    assert result.run_id == request.result.run_id
    dto = a_dto_metricas(result)
    assert dto.reference_id == _REFERENCE_ID and dto.mode == InputMode(mode)
    assert dto.domain == "roi" and dto.reference_policy == request.reference_policy
    assert dto.dice == pytest.approx(2 / 3) and dto.iou == pytest.approx(0.5)
    serialized = serializar_metricas_acotadas(result, limits)
    assert MetricsDTO.model_validate_json(serialized, strict=True) == dto
    assert not {"mask", "solution", "image", "association"} & json.loads(serialized).keys()


@pytest.mark.parametrize("flag", ["confirmed", "authorized_use"])
def test_asociacion_exige_confirmaciones(flag: str, limits: ResourceLimits) -> None:
    payload = _request()
    payload["association"][flag] = False
    with pytest.raises(InvalidReferenceError):
        _parse(payload, limits)


@pytest.mark.parametrize("field", ["input_id", "reference_id"])
def test_digest_de_asociacion_estricto(field: str, limits: ResourceLimits) -> None:
    payload = _request()
    payload["association"][field] = "archivo.png"
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_asociacion_ajena_a_ejecucion(limits: ResourceLimits) -> None:
    payload = _request()
    payload["association"]["input_id"] = "0" * 64
    with pytest.raises(InvalidReferenceError):
        _parse(payload, limits)


@pytest.mark.parametrize("mode,policy", [("2d", "ITKSNAP_LABEL_2"), ("3d", "BRISC_BIN_128")])
def test_politica_incompatible(mode: str, policy: str, limits: ResourceLimits) -> None:
    payload = _request(mode)
    payload["reference_policy"] = policy
    with pytest.raises(InvalidReferenceError):
        _parse(payload, limits)


@pytest.mark.parametrize("field,value", [("evidence", "unknown"), ("confirmed", "true")])
def test_asociacion_no_coacciona_datos(field: str, value: str, limits: ResourceLimits) -> None:
    payload = _request()
    payload["association"][field] = value
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_asociacion_no_admite_texto_arbitrario(limits: ResourceLimits) -> None:
    payload = _request()
    payload["association"]["filename"] = "not-a-valid-field"
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_documented_pair_es_otra_evidencia_declarada(limits: ResourceLimits) -> None:
    payload = _request("3d")
    payload["association"]["evidence"] = "documented_pair"
    assert _parse(payload, limits).association.evidence == "documented_pair"


@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_no_evaluar_snapshot_sin_mascara(mode: str, limits: ResourceLimits) -> None:
    payload = _request(mode)
    payload["snapshot"]["reconstruction"].update(mask=None, boundary_mask=None)
    with pytest.raises(InvalidResultError):
        _parse(payload, limits)


@pytest.mark.parametrize("status", ["MAX_ITERATIONS", "NUMERICAL_FAILURE"])
def test_no_evaluar_snapshot_no_convergente(status: str, limits: ResourceLimits) -> None:
    payload = _request()
    solver = payload["snapshot"]["solver"]
    if status == "MAX_ITERATIONS":
        solver.update(
            status=status, iterations=3, sweeps=3, residual_history=[1.0] * 4, final_residual=1.0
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
    payload["snapshot"]["reconstruction"].update(
        status="NOT_RUN", mask=None, boundary_mask=None, touches_boundary=None
    )
    with pytest.raises(InvalidResultError):
        _parse(payload, limits)


def test_no_evaluar_reconstruccion_fallida(limits: ResourceLimits) -> None:
    payload = _request()
    payload["snapshot"]["reconstruction"].update(
        status="FAILED", mask=None, boundary_mask=None, touches_boundary=None
    )
    with pytest.raises(InvalidResultError):
        _parse(payload, limits)


def test_version_y_campos_estrictos(limits: ResourceLimits) -> None:
    payload = _request()
    payload["contract_version"] = "1"
    with pytest.raises(ValidationError):
        EvaluationRequest.model_validate_json(json.dumps(payload), strict=True)
    payload["contract_version"] = "2"
    payload["solver"] = "not-allowed"
    with pytest.raises(ValidationError):
        _parse(payload, limits)


def test_json_acotado_antes_de_parseo(limits: ResourceLimits) -> None:
    with pytest.raises(ResourceLimitError) as caught:
        parsear_evaluacion_acotada(
            b"!" * 20, limits=replace(limits, max_json_bytes=19), geometry_atol_mm=0.0
        )
    assert caught.value.code == ResourceCode.PAYLOAD_LIMIT


@pytest.mark.parametrize("which", ["image", "reference"])
def test_ambos_archivos_acotados_antes_de_leer(which: str, limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, translation, service = _operations(request)
    huge = b"!" * (limits.max_file_bytes + 1)
    with pytest.raises(ResourceLimitError) as caught:
        evaluar_resultado(
            huge if which == "image" else _IMAGE,
            huge if which == "reference" else _REFERENCE,
            request,
            limits,
            operations,
        )
    assert caught.value.code == ResourceCode.FILE_TOO_LARGE
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize("reference", [b"", b"other reference"])
def test_referencia_distinta_no_llama_lector(reference: bytes, limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, translation, service = _operations(request)
    with pytest.raises(InvalidReferenceError):
        evaluar_resultado(_IMAGE, reference, request, limits, operations)
    assert not translation.calls and service.calls == 0


def test_archivo_original_distinto_no_lee_referencia(limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, translation, service = _operations(request)
    with pytest.raises(InputMismatchError):
        evaluar_resultado(b"other image", _REFERENCE, request, limits, operations)
    assert not translation.calls and service.calls == 0


@pytest.mark.parametrize(
    "fault,expected",
    [
        ("version", InputMismatchError),
        ("read_error", DataReadError),
        ("preview_digest", RuntimeError),
    ],
)
def test_fallo_de_origen_no_ejecuta_referencia(
    fault: str, expected: type[Exception], limits: ResourceLimits
) -> None:
    request = _parse(_request(), limits)
    operations, translation, service = _operations(request, translation_fault=fault)
    with pytest.raises(expected):
        evaluar_resultado(_IMAGE, _REFERENCE, request, limits, operations)
    assert "reference" not in translation.calls and service.calls == 0


@pytest.mark.parametrize(
    "fault,expected",
    [
        ("invalid_reference", InvalidReferenceError),
        ("ref_limit", DataReadError),
        ("geometry", RuntimeError),
        ("roi", RuntimeError),
        ("identity", RuntimeError),
    ],
)
@pytest.mark.parametrize("mode", ["2d", "3d"])
def test_referencia_rechazada_no_calcula_metricas(
    mode: str, fault: str, expected: type[Exception], limits: ResourceLimits
) -> None:
    request = _parse(_request(mode), limits)
    operations, translation, service = _operations(request, translation_fault=fault)
    with pytest.raises(expected):
        evaluar_resultado(_IMAGE, _REFERENCE, request, limits, operations)
    assert translation.calls == ["leer", "preview", "reference"] and service.calls == 0


@pytest.mark.parametrize("fault", ["identity", "mode", "counts", "exception"])
def test_fallo_del_servicio_no_publica_metricas(fault: str, limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    operations, translation, service = _operations(request, service_fault=fault)
    with pytest.raises(RuntimeError):
        evaluar_resultado(_IMAGE, _REFERENCE, request, limits, operations)
    assert translation.calls == ["leer", "preview", "reference"] and service.calls == 1


def test_union_no_puede_exceder_roi(limits: ResourceLimits) -> None:
    request = _parse(_request(), limits)
    mask = np.ones(request.result.mask.shape, dtype=np.bool_)
    mask.flat[0] = False
    request = replace(request, result=replace(request.result, mask=mask))
    operations, _, _ = _operations(request, service_fault="union")
    with pytest.raises(RuntimeError, match="conteos"):
        evaluar_resultado(_IMAGE, _REFERENCE, request, limits, operations)


@pytest.mark.parametrize("shape,dtype", [((1, 1), np.bool_), ((2, 3), np.uint8)])
def test_resultado_interno_rechaza_mascara_incoherente(
    shape: tuple[int, ...], dtype: Any, limits: ResourceLimits
) -> None:
    request = _parse(_request(), limits)
    with pytest.raises(InvalidResultError):
        replace(request.result, mask=np.zeros(shape, dtype=dtype))


def _metric_payload() -> dict[str, Any]:
    return {
        "contract_version": "2",
        "run_id": str(uuid4()),
        "mode": "2d",
        "reference_id": _REFERENCE_ID,
        "reference_policy": "BRISC_BIN_128",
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


@pytest.mark.parametrize(
    "field,value",
    [
        ("dice", 1.0),
        ("iou", 0.9),
        ("dice", None),
        ("iou", -0.1),
        ("true_positives", True),
        ("foreground_count", 3),
        ("reference_count", "2"),
        ("false_negatives", -1),
        ("domain", "whole_volume"),
        ("volume_mm3", 1.0),
        ("reference_policy", "ITKSNAP_LABEL_2"),
        ("reference_id", "filename"),
    ],
)
def test_dto_metricas_rechaza_incoherencias(field: str, value: Any) -> None:
    payload = _metric_payload()
    payload[field] = value
    with pytest.raises(ValidationError):
        MetricsDTO.model_validate_json(json.dumps(payload), strict=True)


def test_dto_ambas_vacias_no_inventa_uno() -> None:
    payload = _metric_payload()
    payload.update(
        foreground_count=0,
        reference_count=0,
        true_positives=0,
        false_positives=0,
        false_negatives=0,
        dice=None,
        iou=None,
    )
    dto = MetricsDTO.model_validate_json(json.dumps(payload), strict=True)
    assert dto.a_dominio().dice is None and dto.a_dominio().iou is None
    payload.update(dice=1.0, iou=1.0)
    with pytest.raises(ValidationError):
        MetricsDTO.model_validate_json(json.dumps(payload), strict=True)


def test_respuesta_exacta_sin_truncar(limits: ResourceLimits) -> None:
    dto = MetricsDTO.model_validate_json(json.dumps(_metric_payload()), strict=True)
    result = ResultadoEvaluacion(dto.run_id, dto.a_dominio())
    content = serializar_metricas_acotadas(result, limits)
    exact_limits = replace(limits, max_response_bytes=len(content))
    assert serializar_metricas_acotadas(result, exact_limits) == content
    with pytest.raises(ResourceLimitError) as caught:
        serializar_metricas_acotadas(result, replace(limits, max_response_bytes=len(content) - 1))
    assert caught.value.code == ResourceCode.PAYLOAD_LIMIT
