"""Transporte de malla y grafica; no genera superficies ni graficas."""

from base64 import b64encode
from dataclasses import replace
from math import isfinite
from typing import Literal, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import model_validator

from capa_2_control.api.dto_arreglos import ArrayDTO, codificar_arreglo
from capa_2_control.api.dto_entrada import RequestDTO
from capa_2_control.casos_uso.ejecucion_segmentacion import (
    GraphStatus,
    MeshExecutionStatus,
    ReconstructionStatus,
    ResultadoEjecucion,
)
from capa_2_control.recursos import ResourceLimitError, ResourceLimits
from contratos.geometria import InputMode
from contratos.segmentacion import VolumeSegmentationResult
from contratos.servicios import MeshData

_TRIANGLE_SIZE = 3
_MESH_RANK = 2
_BASE64_BLOCK = 4
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_AVAILABLE = frozenset({MeshExecutionStatus.OK, MeshExecutionStatus.PARTIAL})
type MeshReason = Literal[
    "MESH_UNAVAILABLE",
    "MESH_FAILED",
    "MESH_INVALID_DATA",
    "MESH_PRECISION_LIMIT",
    "MESH_INDEX_LIMIT",
    "PAYLOAD_LIMIT",
]
type GraphReason = Literal[
    "GRAPH_UNAVAILABLE", "GRAPH_FAILED", "GRAPH_INVALID_FORMAT", "PAYLOAD_LIMIT"
]


class MeshDTO(RequestDTO):
    """Malla RAS+ en mm; modelo estructural de salida, no decoder de clientes."""

    status: MeshExecutionStatus
    vertices: ArrayDTO | None = None
    faces: ArrayDTO | None = None
    frame: Literal["RAS+"] | None = None
    units: Literal["mm"] | None = None
    reason: MeshReason | None = None
    warnings: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validar_estado(self) -> Self:
        if self.status in _AVAILABLE:
            self._validar_malla()
        else:
            self._validar_ausencia()
        return self

    def _validar_malla(self) -> None:
        vertices, faces = self.vertices, self.faces
        if vertices is None or faces is None or self.frame is None or self.units is None:
            raise ValueError("malla disponible requiere arreglos y marco espacial")
        if self.reason is not None:
            raise ValueError("malla disponible no admite motivo de ausencia")
        if (
            vertices.dtype != "float32_le"
            or len(vertices.shape) != _MESH_RANK
            or vertices.shape[1] != _TRIANGLE_SIZE
            or vertices.shape[0] < _TRIANGLE_SIZE
        ):
            raise ValueError("vertices deben ser float32 de forma (m,3)")
        if (
            faces.dtype != "uint32_le"
            or len(faces.shape) != _MESH_RANK
            or faces.shape[1] != _TRIANGLE_SIZE
        ):
            raise ValueError("caras deben ser uint32 de forma (f,3)")

    def _validar_ausencia(self) -> None:
        if any(v is not None for v in (self.vertices, self.faces, self.frame, self.units)):
            raise ValueError("malla ausente no admite arreglos ni marco")
        if self.warnings:
            raise ValueError("malla ausente no admite advertencias de una superficie")
        allowed: set[MeshReason | None]
        if self.status == MeshExecutionStatus.UNAVAILABLE:
            allowed = {
                "MESH_UNAVAILABLE",
                "PAYLOAD_LIMIT",
                "MESH_PRECISION_LIMIT",
                "MESH_INDEX_LIMIT",
            }
        elif self.status == MeshExecutionStatus.FAILED:
            allowed = {"MESH_FAILED", "MESH_INVALID_DATA"}
        else:
            allowed = {None}
        if self.reason not in allowed:
            raise ValueError("motivo incompatible con estado de malla")


class GraphDTO(RequestDTO):
    """PNG de Servicios, sin reconstruir ni interpretar sus puntos."""

    status: GraphStatus
    png_base64: str | None = None
    reason: GraphReason | None = None

    @model_validator(mode="after")
    def validar_estado(self) -> Self:
        if self.status == GraphStatus.OK:
            if (
                self.png_base64 is None
                or not self.png_base64.startswith("iVBORw0KGg")
                or len(self.png_base64) % _BASE64_BLOCK
                or self.reason is not None
            ):
                raise ValueError("grafica OK requiere PNG Base64 y ningun motivo")
        elif self.png_base64 is not None:
            raise ValueError("grafica ausente no admite PNG")
        elif self.status == GraphStatus.UNAVAILABLE:
            if self.reason not in {"GRAPH_UNAVAILABLE", "PAYLOAD_LIMIT"}:
                raise ValueError("grafica no disponible requiere motivo compatible")
        elif self.reason not in {"GRAPH_FAILED", "GRAPH_INVALID_FORMAT"}:
            raise ValueError("grafica fallida requiere motivo compatible")
        return self


def _base64_bytes(nbytes: int) -> int:
    return 4 * ((nbytes + 2) // 3)


def _validar_presupuesto_malla(mesh: MeshData, limits: ResourceLimits) -> None:
    vertices_bytes = mesh.vertices.size * np.dtype("float32").itemsize
    faces_bytes = mesh.faces.size * np.dtype("uint32").itemsize
    limits.validar_arreglo(vertices_bytes)
    limits.validar_arreglo(faces_bytes)
    limits.validar_respuesta(_base64_bytes(vertices_bytes) + _base64_bytes(faces_bytes))


class _MeshPrecisionError(ValueError):
    """La representacion float32 no conserva la malla con el margen exigido."""


def _vertices_transportables(mesh: MeshData, atol_mm: float) -> NDArray[np.float32]:
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        vertices = mesh.vertices.astype(np.float32)
    if not np.all(np.isfinite(vertices)):
        raise _MeshPrecisionError("vertice no representable en float32")
    restored = vertices.astype(np.float64)
    # Desplazamiento euclideo de cada vertice en mm, sin tolerancia relativa.
    delta = restored - mesh.vertices
    displacement = np.hypot(np.hypot(delta[:, 0], delta[:, 1]), delta[:, 2])
    if np.any(displacement > atol_mm):
        raise _MeshPrecisionError("desplazamiento excede tolerancia de transporte")
    try:
        # Reutiliza la validacion de triangulos del contrato; no extrae superficies.
        replace(mesh, vertices=restored)
    except ValueError as exc:
        raise _MeshPrecisionError("triangulo invalido despues de convertir") from exc
    return vertices


def _transportar_malla(
    mesh: MeshData, status: MeshExecutionStatus, limits: ResourceLimits, atol_mm: float
) -> MeshDTO:
    try:
        _validar_presupuesto_malla(mesh, limits)
    except ResourceLimitError:
        return MeshDTO(status=MeshExecutionStatus.UNAVAILABLE, reason="PAYLOAD_LIMIT")
    try:
        mesh = replace(mesh)
    except ValueError:
        return MeshDTO(status=MeshExecutionStatus.FAILED, reason="MESH_INVALID_DATA")
    if np.any(mesh.faces > np.iinfo(np.uint32).max):
        return MeshDTO(status=MeshExecutionStatus.UNAVAILABLE, reason="MESH_INDEX_LIMIT")
    try:
        vertices = _vertices_transportables(mesh, atol_mm)
    except _MeshPrecisionError:
        return MeshDTO(status=MeshExecutionStatus.UNAVAILABLE, reason="MESH_PRECISION_LIMIT")
    return MeshDTO(
        status=status,
        vertices=codificar_arreglo(vertices, max_bytes=limits.max_array_bytes),
        faces=codificar_arreglo(mesh.faces.astype(np.uint32), max_bytes=limits.max_array_bytes),
        frame="RAS+",
        units="mm",
        warnings=mesh.warnings,
    )


def a_dto_malla(
    result: ResultadoEjecucion, *, limits: ResourceLimits, mesh_atol_mm: float
) -> MeshDTO:
    """Adapta la malla existente; los fallos previstos no eliminan la mascara."""
    if isinstance(mesh_atol_mm, bool) or not isfinite(mesh_atol_mm) or mesh_atol_mm < 0:
        raise ValueError("tolerancia de transporte de malla invalida")
    if result.solicitud.mode == InputMode.TWO_D:
        if result.mesh is not None:
            raise ValueError("ejecucion 2D no admite malla")
        return MeshDTO(status=MeshExecutionStatus.NOT_APPLICABLE)
    if result.reconstruction_status != ReconstructionStatus.OK:
        if result.mesh is not None:
            raise ValueError("malla sin reconstruccion valida")
        return MeshDTO(status=MeshExecutionStatus.NOT_RUN)
    return _adaptar_malla_3d(result, limits, mesh_atol_mm)


def _adaptar_malla_3d(
    result: ResultadoEjecucion, limits: ResourceLimits, mesh_atol_mm: float
) -> MeshDTO:
    reconstruction = result.reconstruction
    mesh_result = result.mesh
    if not isinstance(reconstruction, VolumeSegmentationResult):
        raise ValueError("reconstruccion 3D incompatible")
    if mesh_result is None:
        return MeshDTO(status=MeshExecutionStatus.FAILED, reason="MESH_INVALID_DATA")
    if mesh_result.mesh is None:
        if result.mesh_status == MeshExecutionStatus.UNAVAILABLE:
            return MeshDTO(status=MeshExecutionStatus.UNAVAILABLE, reason="MESH_UNAVAILABLE")
        reason: MeshReason = (
            "MESH_INVALID_DATA" if mesh_result.reason == "MESH_BOUNDARY_MISMATCH" else "MESH_FAILED"
        )
        return MeshDTO(status=MeshExecutionStatus.FAILED, reason=reason)
    if mesh_result.mesh.touches_boundary != reconstruction.touches_boundary:
        return MeshDTO(status=MeshExecutionStatus.FAILED, reason="MESH_INVALID_DATA")
    return _transportar_malla(mesh_result.mesh, result.mesh_status, limits, mesh_atol_mm)


def a_dto_grafica(result: ResultadoEjecucion, *, limits: ResourceLimits) -> GraphDTO:
    """Conserva los bytes PNG; comprueba firma y presupuesto antes de Base64."""
    graph = result.graph
    if result.graph_status != GraphStatus.OK:
        if graph is not None:
            raise ValueError("estado sin grafica incompatible con contenido")
        reason: GraphReason = (
            "GRAPH_UNAVAILABLE"
            if result.graph_status == GraphStatus.UNAVAILABLE
            else "GRAPH_FAILED"
        )
        return GraphDTO(status=result.graph_status, reason=reason)
    if (
        graph is None
        or graph.media_type != "image/png"
        or not graph.content.startswith(_PNG_SIGNATURE)
    ):
        return GraphDTO(status=GraphStatus.FAILED, reason="GRAPH_INVALID_FORMAT")
    try:
        limits.validar_respuesta(_base64_bytes(len(graph.content)))
    except ResourceLimitError:
        return GraphDTO(status=GraphStatus.UNAVAILABLE, reason="PAYLOAD_LIMIT")
    return GraphDTO(status=GraphStatus.OK, png_base64=b64encode(graph.content).decode("ascii"))
