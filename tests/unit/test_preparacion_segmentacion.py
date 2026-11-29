"""Pruebas de coordinacion con dobles, sin lector, grafo ni solver reales."""

from dataclasses import replace
from hashlib import sha256
from math import prod
from uuid import uuid4

import numpy as np
import pytest
from scipy.sparse import csr_array

from capa_2_control.casos_uso.preparacion_segmentacion import (
    SelectionCode,
    SelectionError,
    SolicitudSegmentacion,
    preparar_ejecucion,
)
from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import DecodedData, PreviewData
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
from contratos.resultados import SolverResult
from contratos.segmentacion import SegmentationResult, VolumeSegmentationResult
from contratos.seleccion import Selection
from contratos.sistema import LinearSystem
from contratos.solver import InvalidSolverConfigError, SolverConfig, SolverMethod
from contratos.volumen import ROI3DSelection, Seed3D, Seed3DSelection, VolumeData

_CONTENT = b"synthetic fixture, not a medical image"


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


def _request(mode: InputMode = InputMode.TWO_D) -> SolicitudSegmentacion:
    selection: Selection
    if mode == InputMode.TWO_D:
        selection = (
            ROISelection(1, 1, 3, 3),
            SeedSelection((Seed(2, 2, SeedLabel.FOREGROUND), Seed(1, 1, SeedLabel.BACKGROUND))),
        )
    else:
        selection = (
            ROI3DSelection(1, 1, 1, 3, 3, 3),
            Seed3DSelection(
                (Seed3D(2, 2, 2, SeedLabel.FOREGROUND), Seed3D(1, 1, 1, SeedLabel.BACKGROUND))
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
    """Devuelve arreglos y un sistema algebraico ficticio, no Random Walker."""

    def __init__(self, fault: str = "") -> None:
        self.fault = fault
        self.calls: list[str] = []
        self.read_limits: DataReadLimits | None = None
        self.received_selection: Selection | None = None

    def leer_datos(self, content: bytes, mode: InputMode, *, limits: DataReadLimits) -> DecodedData:
        self.calls.append("leer")
        self.read_limits = limits
        if self.fault == "read_error":
            raise DataReadError(DataReadCode.INVALID_IMAGE)
        geometry = _geometry(mode)
        if self.fault == "shape":
            geometry = InputGeometry(InputMode.TWO_D, (4, 4), (4, 4), "PNG")
        if self.fault == "mode":
            geometry = _geometry(InputMode.THREE_D)
        digest = "0" * 64 if self.fault == "digest" else sha256(content).hexdigest()
        return DecodedData(geometry, np.ones(geometry.work_shape, dtype=np.uint8), digest)

    def previsualizar(self, data: DecodedData) -> PreviewData:
        self.calls.append("preview")
        geometry = data.geometry
        if self.fault == "preview_geometry":
            geometry = InputGeometry(InputMode.TWO_D, (4, 3), (4, 3), "PNG")
        return PreviewData(
            geometry,
            np.zeros(geometry.work_shape, dtype=np.uint8),
            1.0,
            1.0,
            "0" * 64 if self.fault == "preview_digest" else data.source_digest,
            "fixture-v2" if self.fault == "version" else "fixture-v1",
            ("CONSTANT_INTENSITY",),
        )

    def preparar_roi(self, data: DecodedData, selection: Selection) -> PreparedROI:
        self.calls.append("preparar")
        self.received_selection = selection
        roi, _seeds = selection
        geometry = data.geometry
        if self.fault == "prepared_geometry":
            geometry = replace(geometry)
        if self.fault == "prepared_roi":
            roi = ROISelection(0, 1, 2, 3)
        shape = forma_roi(geometry, roi)
        pixels = np.zeros(shape, dtype=np.float32)
        policy = "other" if self.fault == "normalization" else "roi_minmax_v1"
        normalized: ImageData | VolumeData
        if isinstance(roi, ROISelection):
            normalized = ImageData(pixels, geometry.source_format, policy)
        else:
            normalized = VolumeData(pixels, geometry.source_format, policy, geometry, roi.origin)
        return PreparedROI(
            geometry,
            roi,
            normalized,
            NormalizationRecord(1.0, 1.0),
            np.array([1 if self.fault == "seed_position" else 0, prod(shape) - 1], dtype=np.int64),
            np.array([1, 0] if self.fault == "seed_label" else [0, 1], dtype=np.uint8),
        )

    def construir_sistema(
        self, prepared: PreparedROI, model_config: ModelConfig
    ) -> SystemBuildResult:
        self.calls.append("construir")
        shape = forma_roi(prepared.geometry, prepared.roi)
        indices = prepared.seed_flat_indices.copy()
        values = prepared.seed_values.copy()
        if self.fault == "system_seeds":
            indices[0] = 1
        if self.fault == "system_labels":
            values = values[::-1].copy()
        unknown = np.setdiff1d(np.arange(prod(shape), dtype=np.int64), indices)
        context = ReconstructionContext(
            geometry=(
                replace(prepared.geometry) if self.fault == "system_geometry" else prepared.geometry
            ),
            roi=prepared.roi,
            shape=shape,
            seed_flat_indices=indices,
            seed_values=values,
            unknown_flat_indices=unknown,
            normalization_record=(
                NormalizationRecord(0.0, 1.0)
                if self.fault == "system_normalization"
                else prepared.normalization_record
            ),
            model_config=(
                replace(model_config, beta=3.0) if self.fault == "system_model" else model_config
            ),
        )
        system = LinearSystem(csr_array(np.eye(unknown.size)), np.zeros(unknown.size))
        build = SystemBuildResult(system, context, calcular_digest_sistema(system))
        if self.fault == "system_digest":
            # Simula una mutacion indebida del CSR despues de crear el contrato.
            build.system.A.data = build.system.A.data.copy()
            build.system.A.data[0] = 2.0
        return build

    def reconstruir(
        self, context: ReconstructionContext, result: SolverResult
    ) -> SegmentationResult | VolumeSegmentationResult:
        raise AssertionError("PL-03.2 no debe reconstruir")


@pytest.mark.parametrize("mode", list(InputMode))
def test_prepara_ambos_modos(mode: InputMode, limits: ResourceLimits) -> None:
    request = _request(mode)
    translation = TranslationDouble()
    result = preparar_ejecucion(_CONTENT, request, limits, translation)
    assert translation.calls == ["leer", "preview", "preparar", "construir"]
    assert translation.received_selection is request.selection
    assert result.solicitud is request
    assert result.preview_warnings == ("CONSTANT_INTENSITY",)
    assert result.build.context.roi == request.selection[0]
    assert result.build.context.model_config == request.model
    assert result.build.system.n == prod(result.build.context.shape) - 2
    assert result.build.system_digest == calcular_digest_sistema(result.build.system)
    assert translation.read_limits == DataReadLimits(
        max_decompressed_bytes=limits.max_decompressed_bytes,
        max_axis_length=limits.max_axis_length,
        max_domain_elements=limits.max_domain_elements,
    )


@pytest.mark.parametrize(
    "fault,calls",
    [
        ("digest", ["leer"]),
        ("mode", ["leer"]),
        ("preview_digest", ["leer", "preview"]),
        ("preview_geometry", ["leer", "preview"]),
        ("prepared_geometry", ["leer", "preview", "preparar"]),
        ("prepared_roi", ["leer", "preview", "preparar"]),
        ("seed_position", ["leer", "preview", "preparar"]),
        ("seed_label", ["leer", "preview", "preparar"]),
        ("normalization", ["leer", "preview", "preparar"]),
        ("system_seeds", ["leer", "preview", "preparar", "construir"]),
        ("system_labels", ["leer", "preview", "preparar", "construir"]),
        ("system_geometry", ["leer", "preview", "preparar", "construir"]),
        ("system_normalization", ["leer", "preview", "preparar", "construir"]),
        ("system_model", ["leer", "preview", "preparar", "construir"]),
        ("system_digest", ["leer", "preview", "preparar", "construir"]),
    ],
)
def test_rechaza_respuesta_incoherente(
    fault: str, calls: list[str], limits: ResourceLimits
) -> None:
    translation = TranslationDouble(fault)
    with pytest.raises(RuntimeError):
        preparar_ejecucion(_CONTENT, _request(), limits, translation)
    assert translation.calls == calls


@pytest.mark.parametrize("fault,calls", [("shape", ["leer"]), ("version", ["leer", "preview"])])
def test_rechaza_identidad_de_dominio(fault: str, calls: list[str], limits: ResourceLimits) -> None:
    translation = TranslationDouble(fault)
    with pytest.raises(InputMismatchError):
        preparar_ejecucion(_CONTENT, _request(), limits, translation)
    assert translation.calls == calls


def test_rechaza_otro_archivo_antes_de_leer(limits: ResourceLimits) -> None:
    translation = TranslationDouble()
    with pytest.raises(InputMismatchError):
        preparar_ejecucion(b"otro", _request(), limits, translation)
    assert not translation.calls


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("max_file_bytes", 1, ResourceCode.FILE_TOO_LARGE),
        ("max_axis_length", 2, ResourceCode.DECOMPRESSED_LIMIT),
        ("max_domain_elements", 5, ResourceCode.DECOMPRESSED_LIMIT),
        ("max_roi_elements", 3, ResourceCode.ROI_LIMIT),
        ("max_seeds", 1, ResourceCode.ROI_LIMIT),
        ("max_unknowns", 1, ResourceCode.ROI_LIMIT),
        ("max_iterations", 1, ResourceCode.INVALID_SOLVER_CONFIG),
    ],
)
def test_presupuesto_antes_de_lectura(
    field: str, value: int, code: ResourceCode, limits: ResourceLimits
) -> None:
    translation = TranslationDouble()
    with pytest.raises(ResourceLimitError) as error:
        preparar_ejecucion(_CONTENT, _request(), replace(limits, **{field: value}), translation)
    assert error.value.code == code
    assert not translation.calls


def test_limite_real_despues_de_leer(limits: ResourceLimits) -> None:
    translation = TranslationDouble()
    with pytest.raises(ResourceLimitError) as error:
        preparar_ejecucion(
            _CONTENT, _request(), replace(limits, max_decompressed_bytes=1), translation
        )
    assert error.value.code == ResourceCode.DECOMPRESSED_LIMIT
    assert translation.calls == ["leer"]


def test_error_tipado_del_lector(limits: ResourceLimits) -> None:
    translation = TranslationDouble("read_error")
    with pytest.raises(DataReadError) as error:
        preparar_ejecucion(_CONTENT, _request(), limits, translation)
    assert error.value.code == DataReadCode.INVALID_IMAGE
    assert translation.calls == ["leer"]


def test_rechaza_x0_proporcionado(limits: ResourceLimits) -> None:
    request = _request()
    request = replace(request, solver=replace(request.solver, x0=np.zeros(2)))
    translation = TranslationDouble()
    with pytest.raises(InvalidSolverConfigError):
        preparar_ejecucion(_CONTENT, request, limits, translation)
    assert not translation.calls


@pytest.mark.parametrize(
    "roi,seeds,expected",
    [
        (
            ROISelection(1, 1, 5, 3),
            SeedSelection((Seed(1, 1, SeedLabel.BACKGROUND), Seed(2, 2, SeedLabel.FOREGROUND))),
            SelectionCode.INVALID_ROI,
        ),
        (
            ROISelection(1, 1, 3, 3),
            SeedSelection((Seed(1, 1, SeedLabel.BACKGROUND), Seed(0, 0, SeedLabel.FOREGROUND))),
            SelectionCode.SEED_OUT_OF_BOUNDS,
        ),
        (
            ROISelection(1, 1, 3, 2),
            SeedSelection((Seed(1, 1, SeedLabel.BACKGROUND), Seed(2, 1, SeedLabel.FOREGROUND))),
            SelectionCode.NO_UNKNOWNS,
        ),
    ],
)
def test_rechaza_seleccion_2d(
    roi: ROISelection, seeds: SeedSelection, expected: SelectionCode, limits: ResourceLimits
) -> None:
    translation = TranslationDouble()
    request = replace(_request(), selection=(roi, seeds))
    with pytest.raises(SelectionError) as error:
        preparar_ejecucion(_CONTENT, request, limits, translation)
    assert error.value.code == expected
    assert not translation.calls


@pytest.mark.parametrize(
    "roi,seeds,expected",
    [
        (
            ROI3DSelection(1, 1, 1, 3, 3, 5),
            Seed3DSelection(
                (Seed3D(1, 1, 1, SeedLabel.BACKGROUND), Seed3D(2, 2, 2, SeedLabel.FOREGROUND))
            ),
            SelectionCode.INVALID_ROI,
        ),
        (
            ROI3DSelection(1, 1, 1, 3, 3, 3),
            Seed3DSelection(
                (Seed3D(1, 1, 1, SeedLabel.BACKGROUND), Seed3D(0, 0, 0, SeedLabel.FOREGROUND))
            ),
            SelectionCode.SEED_OUT_OF_BOUNDS,
        ),
        (
            ROI3DSelection(1, 1, 1, 3, 2, 2),
            Seed3DSelection(
                (Seed3D(1, 1, 1, SeedLabel.BACKGROUND), Seed3D(2, 1, 1, SeedLabel.FOREGROUND))
            ),
            SelectionCode.NO_UNKNOWNS,
        ),
    ],
)
def test_rechaza_seleccion_3d(
    roi: ROI3DSelection, seeds: Seed3DSelection, expected: SelectionCode, limits: ResourceLimits
) -> None:
    translation = TranslationDouble()
    request = replace(_request(InputMode.THREE_D), selection=(roi, seeds))
    with pytest.raises(SelectionError) as error:
        preparar_ejecucion(_CONTENT, request, limits, translation)
    assert error.value.code == expected
    assert not translation.calls


@pytest.mark.parametrize("mode", list(InputMode))
def test_rechaza_seleccion_de_otro_modo(mode: InputMode, limits: ResourceLimits) -> None:
    other_mode = InputMode.THREE_D if mode == InputMode.TWO_D else InputMode.TWO_D
    request = replace(_request(mode), selection=_request(other_mode).selection)
    translation = TranslationDouble()
    with pytest.raises(SelectionError) as error:
        preparar_ejecucion(_CONTENT, request, limits, translation)
    assert error.value.code == SelectionCode.INVALID_ROI
    assert not translation.calls


@pytest.mark.parametrize("fault", ["seed_position", "seed_label", "system_seeds", "system_labels"])
def test_rechaza_correspondencia_3d(fault: str, limits: ResourceLimits) -> None:
    translation = TranslationDouble(fault)
    with pytest.raises(RuntimeError):
        preparar_ejecucion(_CONTENT, _request(InputMode.THREE_D), limits, translation)
    assert translation.calls[-1] == ("construir" if fault.startswith("system") else "preparar")
