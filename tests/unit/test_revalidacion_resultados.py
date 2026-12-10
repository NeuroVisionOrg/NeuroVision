"""Revalidacion de origen 2D/3D con un lector y una vista sinteticos."""

from dataclasses import replace
from hashlib import sha256

import numpy as np
import pytest

from capa_2_control.casos_uso.previsualizacion import InputMismatchError
from capa_2_control.casos_uso.revalidacion_resultados import IdentidadResultado, revalidar_origen
from capa_2_control.recursos import ResourceCode, ResourceLimitError, ResourceLimits
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import DecodedData, PreviewData
from contratos.geometria import InputGeometry, InputMode, SpatialGeometry

_CONTENT = b"original synthetic fixture"
_DIGEST = sha256(_CONTENT).hexdigest()
_VERSION = "fixture-v1"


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
    transform = np.eye(4, dtype=np.int64)
    transform[0, 0] = -1
    transform[0, 3] = 2
    spatial = SpatialGeometry(
        h_original=transform.astype(np.float64),
        h_work=np.eye(4, dtype=np.float64),
        t_work_to_original=transform,
        spacing_mm=(1.0, 1.0, 1.0),
        axis_codes=("R", "A", "S"),
        affine_source="fixture",
        atol_mm=1e-8,
    )
    return InputGeometry(mode, (3, 4, 3), (3, 4, 3), "NIfTI", spatial)


def _identity(mode: InputMode) -> IdentidadResultado:
    return IdentidadResultado(
        input_id=_DIGEST, preparation_version=_VERSION, geometry=_geometry(mode)
    )


class PreviewDouble:
    """Solo expone lectura y vista; no dispone de grafo ni solver."""

    def __init__(self, geometry: InputGeometry, fault: str = "") -> None:
        self.geometry = geometry
        self.fault = fault
        self.calls: list[str] = []
        self.read_limits: DataReadLimits | None = None
        self.data: DecodedData | None = None
        self.preview: PreviewData | None = None

    def leer_datos(self, content: bytes, mode: InputMode, *, limits: DataReadLimits) -> DecodedData:
        self.calls.append("leer")
        self.read_limits = limits
        if self.fault == "read_error":
            raise DataReadError(DataReadCode.INVALID_IMAGE)
        geometry = self.geometry
        digest = "0" * 64 if self.fault == "digest" else sha256(content).hexdigest()
        self.data = DecodedData(geometry, np.ones(geometry.work_shape, dtype=np.float64), digest)
        return self.data

    def previsualizar(self, data: DecodedData) -> PreviewData:
        self.calls.append("preview")
        assert data is self.data
        geometry = data.geometry
        if self.fault == "preview_geometry":
            geometry = replace(geometry, source_format="otro")
        self.preview = PreviewData(
            geometry,
            np.zeros(geometry.work_shape, dtype=np.uint8),
            1.0,
            1.0,
            "0" * 64 if self.fault == "preview_digest" else data.source_digest,
            "fixture-v2" if self.fault == "version" else _VERSION,
        )
        return self.preview


@pytest.mark.parametrize("mode", list(InputMode))
def test_revalida_original_y_version(mode: InputMode, limits: ResourceLimits) -> None:
    identity = _identity(mode)
    operations = PreviewDouble(_geometry(mode))
    result = revalidar_origen(_CONTENT, identity, limits, operations)
    assert result.data is operations.data
    assert result.preview is operations.preview
    assert result.data.source_digest == identity.input_id
    assert result.preview.preparation_version == identity.preparation_version
    assert operations.calls == ["leer", "preview"]
    assert operations.read_limits == DataReadLimits(
        max_decompressed_bytes=limits.max_decompressed_bytes,
        max_axis_length=limits.max_axis_length,
        max_domain_elements=limits.max_domain_elements,
    )


@pytest.mark.parametrize("mode", list(InputMode))
def test_archivo_distinto_no_invoca_lector(mode: InputMode, limits: ResourceLimits) -> None:
    identity = _identity(mode)
    operations = PreviewDouble(identity.geometry)
    with pytest.raises(InputMismatchError):
        revalidar_origen(_CONTENT + b"!", identity, limits, operations)
    assert not operations.calls


@pytest.mark.parametrize(
    "field,code",
    [
        ("max_file_bytes", ResourceCode.FILE_TOO_LARGE),
        ("max_axis_length", ResourceCode.DECOMPRESSED_LIMIT),
        ("max_domain_elements", ResourceCode.DECOMPRESSED_LIMIT),
    ],
)
def test_limites_antes_de_lectura(field: str, code: ResourceCode, limits: ResourceLimits) -> None:
    identity = _identity(InputMode.THREE_D)
    operations = PreviewDouble(identity.geometry)
    with pytest.raises(ResourceLimitError) as caught:
        revalidar_origen(_CONTENT, identity, replace(limits, **{field: 1}), operations)
    assert caught.value.code == code
    assert not operations.calls


def test_limite_de_datos_decodificados(limits: ResourceLimits) -> None:
    identity = _identity(InputMode.THREE_D)
    operations = PreviewDouble(identity.geometry)
    with pytest.raises(ResourceLimitError) as caught:
        revalidar_origen(_CONTENT, identity, replace(limits, max_decompressed_bytes=1), operations)
    assert caught.value.code == ResourceCode.DECOMPRESSED_LIMIT
    assert operations.calls == ["leer"]


@pytest.mark.parametrize("fault", ["digest", "preview_digest", "preview_geometry"])
def test_inconsistencia_del_puerto_no_es_error_del_cliente(
    fault: str, limits: ResourceLimits
) -> None:
    identity = _identity(InputMode.TWO_D)
    operations = PreviewDouble(identity.geometry, fault)
    with pytest.raises(RuntimeError):
        revalidar_origen(_CONTENT, identity, limits, operations)
    assert operations.calls == (["leer"] if fault == "digest" else ["leer", "preview"])


def test_modo_del_lector_incompatible(limits: ResourceLimits) -> None:
    identity = _identity(InputMode.TWO_D)
    operations = PreviewDouble(_geometry(InputMode.THREE_D))
    with pytest.raises(RuntimeError):
        revalidar_origen(_CONTENT, identity, limits, operations)
    assert operations.calls == ["leer"]


def test_preserva_error_tipado_del_lector(limits: ResourceLimits) -> None:
    identity = _identity(InputMode.TWO_D)
    operations = PreviewDouble(identity.geometry, "read_error")
    with pytest.raises(DataReadError) as caught:
        revalidar_origen(_CONTENT, identity, limits, operations)
    assert caught.value.code == DataReadCode.INVALID_IMAGE
    assert operations.calls == ["leer"]


@pytest.mark.parametrize("mode", list(InputMode))
def test_version_de_preparacion_distinta(mode: InputMode, limits: ResourceLimits) -> None:
    identity = _identity(mode)
    operations = PreviewDouble(identity.geometry, "version")
    with pytest.raises(InputMismatchError, match="version"):
        revalidar_origen(_CONTENT, identity, limits, operations)
    assert operations.calls == ["leer", "preview"]


@pytest.mark.parametrize("mode", list(InputMode))
def test_formato_distinto(mode: InputMode, limits: ResourceLimits) -> None:
    identity = _identity(mode)
    operations = PreviewDouble(replace(identity.geometry, source_format="otro"))
    with pytest.raises(InputMismatchError, match="geometria"):
        revalidar_origen(_CONTENT, identity, limits, operations)
    assert operations.calls == ["leer"]


def test_forma_distinta_2d(limits: ResourceLimits) -> None:
    identity = _identity(InputMode.TWO_D)
    operations = PreviewDouble(InputGeometry(InputMode.TWO_D, (4, 3), (4, 3), "PNG"))
    with pytest.raises(InputMismatchError, match="geometria"):
        revalidar_origen(_CONTENT, identity, limits, operations)
    assert operations.calls == ["leer"]


@pytest.mark.parametrize("field", ["translation", "spacing", "source", "transform", "shape"])
def test_geometria_3d_valida_pero_distinta(field: str, limits: ResourceLimits) -> None:
    identity = _identity(InputMode.THREE_D)
    geometry = identity.geometry
    spatial = geometry.spatial
    assert spatial is not None
    if field == "translation":
        h_work = spatial.h_work.copy()
        h_original = spatial.h_original.copy()
        h_work[0, 3] += 1
        h_original[0, 3] += 1
        spatial = replace(spatial, h_work=h_work, h_original=h_original)
    elif field == "spacing":
        h_work = np.diag([2.0, 2.0, 2.0, 1.0])
        spatial = replace(
            spatial,
            h_work=h_work,
            h_original=h_work @ spatial.t_work_to_original,
            spacing_mm=(2.0, 2.0, 2.0),
        )
    elif field == "source":
        spatial = replace(spatial, affine_source="other")
    elif field == "transform":
        spatial = replace(
            spatial,
            h_original=spatial.h_work,
            t_work_to_original=np.eye(4, dtype=np.int64),
        )
    else:
        geometry = replace(geometry, original_shape=(3, 3, 4), work_shape=(3, 3, 4))
    operations = PreviewDouble(replace(geometry, spatial=spatial))
    with pytest.raises(InputMismatchError, match="geometria"):
        revalidar_origen(_CONTENT, identity, limits, operations)
    assert operations.calls == ["leer"]


def test_tolerancia_interna_no_es_campo_de_identidad(limits: ResourceLimits) -> None:
    identity = _identity(InputMode.THREE_D)
    spatial = identity.geometry.spatial
    assert spatial is not None
    geometry = replace(identity.geometry, spatial=replace(spatial, atol_mm=0.0))
    result = revalidar_origen(_CONTENT, identity, limits, PreviewDouble(geometry))
    assert result.data.geometry is geometry
