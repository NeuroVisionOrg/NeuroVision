"""Exportaciones en memoria del diagnóstico numérico y del plano segmentado."""

import csv
import json
from collections.abc import Buffer
from dataclasses import asdict
from io import BytesIO, StringIO

import numpy as np
from PIL import Image

from contratos.exportacion import NumericExportData, ProcessedImageExportData
from contratos.fallos_segmentacion import ExportLimitError
from contratos.servicios import ExportResult


class _SalidaLimitada(BytesIO):
    """Impide que la salida binaria supere el presupuesto entregado por Control."""

    def __init__(self, limite: int) -> None:
        super().__init__()
        self.limite = limite

    def write(self, datos: Buffer, /) -> int:
        """Comprueba el tamaño antes de escribir cada bloque."""
        if self.tell() + memoryview(datos).nbytes > self.limite:
            raise ExportLimitError("La exportación supera el límite de bytes.")
        return super().write(datos)


def exportar_imagen(data: ProcessedImageExportData, *, max_bytes: int) -> ExportResult:
    """Superpone el área marcada y el contorno disponible en el plano recibido."""
    rgb = np.repeat(data.view[:, :, None], 3, axis=2)
    x, y = data.origin_xy
    alto, ancho = data.mask.shape
    bloque = rgb[y : y + alto, x : x + ancho]
    gris = bloque[data.mask].astype(np.uint16)
    bloque[data.mask] = (gris + np.array([0, 190, 170], dtype=np.uint16)) // 2
    if data.boundary_mask is not None:
        bloque[data.boundary_mask] = (255, 200, 0)
    with _SalidaLimitada(max_bytes) as salida, Image.fromarray(rgb) as imagen:
        imagen.save(salida, format="PNG")
        return ExportResult(data.filename, "image/png", salida.getvalue())


def _texto_seguro(valor: object) -> object:
    """Protege texto externo que una hoja de cálculo podría interpretar como fórmula."""
    if isinstance(valor, str) and (
        valor.lstrip().startswith(("=", "+", "-", "@")) or valor.startswith(("\t", "\r", "\n"))
    ):
        return "'" + valor
    return valor


def _campos_csv(data: NumericExportData) -> dict[str, object]:
    """Reúne identidad, configuración, selección y métricas del mismo snapshot."""
    diag = data.diagnostic
    roi, semillas = data.selection
    columnas: dict[str, object] = {
        "run_id": str(data.run_id),
        "system_id": data.system_id,
        "mode": data.mode.value,
        "preparation_version": data.preparation_version,
        "method": diag.method.value,
        "omega": diag.omega_used,
        "rtol": diag.rtol,
        "atol": diag.atol,
        "max_iterations": diag.max_iterations,
        "initialization": diag.initialization,
        "beta": data.model.beta,
        "threshold": data.model.threshold,
        "status": diag.status.value,
        "stopping_threshold": diag.stopping_threshold,
        "sweeps": diag.sweeps,
        "elapsed_seconds": diag.elapsed_seconds,
        "iterations": diag.iterations,
        "initial_residual": diag.initial_residual,
        "final_residual": diag.final_residual,
        "failure_code": diag.failure_code,
        "failed_at_sweep": diag.failed_at_sweep,
        "reconstruction_status": data.reconstruction_status,
        "connectivity": data.connectivity,
        "probability_atol": data.probability_atol,
    }
    for nombre, campos in (
        ("roi", asdict(roi)),
        ("seeds", asdict(semillas)),
        ("model", asdict(data.model)),
        ("normalization", asdict(data.normalization)),
    ):
        columnas[nombre] = json.dumps(campos, ensure_ascii=False, separators=(",", ":"))
    metricas = asdict(data.metrics) if data.metrics is not None else {}
    for nombre in (
        "reference_id",
        "reference_policy",
        "domain",
        "foreground_count",
        "reference_count",
        "true_positives",
        "false_positives",
        "false_negatives",
        "dice",
        "iou",
        "volume_mm3",
    ):
        columnas[nombre] = metricas.get(nombre)
    return columnas


def exportar_numerico(data: NumericExportData, *, max_bytes: int) -> ExportResult:
    """Exporta el historial residual con las semillas solo en la primera fila.

    La columna seeds vacía en las filas posteriores representa la misma
    selección de semillas de la ejecución, no una selección vacía.
    """
    columnas = _campos_csv(data)
    valores = tuple(_texto_seguro(valor) for valor in columnas.values())

    # Las semillas pertenecen a toda la ejecución y solo se escriben una vez.
    valores_sin_semillas = tuple(
        "" if nombre == "seeds" else valor for nombre, valor in zip(columnas, valores, strict=True)
    )

    with _SalidaLimitada(max_bytes) as salida, StringIO(newline="") as linea:
        escritor = csv.writer(linea)

        def escribir(campos: tuple[object, ...]) -> None:
            """Codifica una fila con comillas CSV y aplica el límite en bytes UTF-8."""
            linea.seek(0)
            linea.truncate()
            escritor.writerow(campos)
            salida.write(linea.getvalue().encode("utf-8"))

        escribir((*columnas, "iteration", "residual"))

        for indice, residuo in enumerate(data.diagnostic.residual_history):
            campos = valores if indice == 0 else valores_sin_semillas
            escribir((*campos, indice, residuo))

        if not data.diagnostic.residual_history:
            escribir((*valores, None, None))

        return ExportResult(f"diagnostico-{data.run_id}.csv", "text/csv", salida.getvalue())
