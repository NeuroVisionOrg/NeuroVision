"""Pruebas de la reconstrucción de una máscara 2D a partir de una solución conocida."""

import numpy as np

from capa_3_traduccion.reconstruccion import reconstruir
from contratos.geometria import InputGeometry, InputMode
from contratos.imagen import ROISelection
from contratos.reconstruccion import ModelConfig, NormalizationRecord, ReconstructionContext
from contratos.resultados import SolverResult, SolverStatus
from contratos.solver import SolverMethod


def test_reconstruir_coloca_la_solucion_y_conserva_las_semillas() -> None:
    """Comprueba las probabilidades y la máscara en las cuatro posiciones del recorte."""
    # El contexto recuerda qué posiciones eran semillas y cuáles eran incógnitas.
    geometria = InputGeometry(
        mode=InputMode.TWO_D,
        original_shape=(2, 2),
        work_shape=(2, 2),
        source_format="PNG",
    )
    contexto = ReconstructionContext(
        geometry=geometria,
        roi=ROISelection(x_min=0, y_min=0, x_max=2, y_max=2),
        shape=(2, 2),
        seed_flat_indices=np.array([0, 1], dtype=np.int64),
        seed_values=np.array([0, 1], dtype=np.uint8),
        unknown_flat_indices=np.array([2, 3], dtype=np.int64),
        normalization_record=NormalizationRecord(minimum=80.0, maximum=80.0),
        model_config=ModelConfig(beta=2.0, threshold=0.5),
    )

    # Simulamos el caso en que el solver recibió la solución exacta desde el inicio.
    resultado_solver = SolverResult(
        method=SolverMethod.SOR,
        status=SolverStatus.CONVERGED,
        solution=np.array([1 / 3, 2 / 3], dtype=np.float64),
        iterations=0,
        sweeps=0,
        initial_residual=0.0,
        final_residual=0.0,
        residual_history=(0.0,),
        elapsed_seconds=0.0,
        omega_used=1.0,
        rtol=1e-6,
        atol=0.0,
        max_iterations=100,
        stopping_threshold=1e-6,
        initialization="provided",
    )

    resultado = reconstruir(contexto, resultado_solver)

    # La primera fila conserva las semillas. La segunda recibe C y D, en ese orden.
    np.testing.assert_allclose(
        resultado.probability_map,
        [[0.0, 1.0], [1 / 3, 2 / 3]],
    )
    np.testing.assert_array_equal(
        resultado.mask,
        [[False, True], [False, True]],
    )
    assert resultado.touches_boundary
