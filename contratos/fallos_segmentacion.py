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


class SelectionCode(StrEnum):
    INVALID_ROI = "INVALID_ROI"
    SEED_OUT_OF_BOUNDS = "SEED_OUT_OF_BOUNDS"
    MISSING_SEED_CLASS = "MISSING_SEED_CLASS"
    DUPLICATE_SEEDS = "DUPLICATE_SEEDS"
    NO_UNKNOWNS = "NO_UNKNOWNS"


class SelectionError(ValueError):
    """Seleccion rechazada antes de resolver; conserva compatibilidad con ValueError."""

    def __init__(self, code: SelectionCode, message: str | None = None) -> None:
        super().__init__(code.value if message is None else message)
        self.code = code


class InvalidReferenceError(ValueError):
    """Referencia incompatible, no autorizada o sin asociacion confirmada."""


class InvalidResultError(ValueError):
    """Resultado reenviado que no satisface las precondiciones de una operacion."""


class ExportUnavailableError(ValueError):
    """No se puede generar una exportacion solicitada en las condiciones recibidas."""


class ExportLimitError(ValueError):
    """La generacion de la exportacion excederia el presupuesto recibido."""
