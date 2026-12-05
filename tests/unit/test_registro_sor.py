"""Registro de SOR por tamaño (PF-02): lo registrado es coherente con la ejecución."""

import numpy as np
import pytest

from scripts.registro_sor import Medicion, registrar
from tests.apoyo.sistemas_3d import caso_fantoma_fx05


def test_registro_de_un_caso_que_converge() -> None:
    caso = caso_fantoma_fx05(8)
    registro = registrar("3D 8x8x8", caso, 1.8, Medicion(repeticiones=2))
    assert registro.estado == "CONVERGED"
    assert (registro.n, registro.voxeles, registro.semillas) == (208, 512, 304)
    assert registro.nnz == caso.sistema.A.nnz
    assert registro.iteraciones > 0
    assert registro.residuo_final is not None
    assert registro.residuo_final <= registro.umbral
    assert registro.error_final is not None
    assert registro.error_final < 1e-4
    assert len(registro.tiempos) == 2
    assert all(np.isfinite(t) and t >= 0 for t in registro.tiempos)
    assert registro.memoria_pico_mib is not None
    assert registro.memoria_pico_mib > 0


def test_un_caso_que_no_converge_no_tiene_error_final() -> None:
    caso = caso_fantoma_fx05(8)
    # Con un máximo de 3 barridos no alcanza: no hay solución con la cual medir error.
    registro = registrar("3D 8x8x8", caso, 1.8, Medicion(repeticiones=1, max_iterations=3))
    assert registro.estado == "MAX_ITERATIONS"
    assert registro.iteraciones == 3
    assert registro.error_final is None
    assert "MAX_ITERATIONS" in registro.fila()
    assert "| - |" in registro.fila()


@pytest.mark.parametrize("campo", ["CONVERGED", "1.8", "208"])
def test_la_fila_de_la_tabla_muestra_los_datos(campo: str) -> None:
    fila = registrar("3D 8x8x8", caso_fantoma_fx05(8), 1.8, Medicion(repeticiones=1)).fila()
    assert campo in fila


def test_sin_calentamiento_la_memoria_queda_sin_medir() -> None:
    registro = registrar("3D 8x8x8", caso_fantoma_fx05(8), 1.0, Medicion(1, calentar=False))
    assert registro.memoria_pico_mib is None
    assert registro.fila().endswith("| - |")
