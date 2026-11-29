"""Fallos previstos entre capas; sin dependencias de Control ni HTTP."""

from enum import StrEnum


class SystemBuildCode(StrEnum):
    INVALID_WEIGHTS = "INVALID_WEIGHTS"
    UNSEEDED_COMPONENT = "UNSEEDED_COMPONENT"
    INVALID_SYSTEM = "INVALID_SYSTEM"


class SystemBuildError(ValueError):
    """Traduccion no pudo aceptar el sistema; no se debe invocar SOR."""

    def __init__(self, code: SystemBuildCode) -> None:
        super().__init__(code.value)
        self.code = code


class ReconstructionError(ValueError):
    """Fallo previsto al reconstruir una solucion convergente."""


class MeshError(ValueError):
    """Fallo previsto de extraccion de una superficie."""


class GraphError(ValueError):
    """Fallo previsto al generar la grafica del diagnostico."""
