"""Gráfica PNG del residuo real de la ejecución numérica."""

from io import BytesIO

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from contratos.resultados import SolverResult
from contratos.servicios import ExportResult


def generar_grafica(result: SolverResult) -> ExportResult | None:
    """Dibuja el residuo en escala lineal, incluida la observación inicial en cero."""
    historial = result.residual_history
    if not historial:
        return None
    figura = Figure(figsize=(6, 3.5), layout="constrained")
    lienzo = FigureCanvasAgg(figura)
    eje = figura.subplots()
    eje.plot(range(len(historial)), historial, marker="." if len(historial) == 1 else None)
    eje.set(xlabel="Iteración", ylabel="Residuo", title="Convergencia de SOR")
    eje.grid(alpha=0.25)
    with BytesIO() as salida:
        lienzo.print_png(salida)  # type: ignore[no-untyped-call]
        return ExportResult("convergencia-sor.png", "image/png", salida.getvalue())
