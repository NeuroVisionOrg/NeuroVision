"""Los sistemas sintéticos usados como casos SPD lo son también en aritmética de máquina.

Hallazgo de la auditoría R2: con contrastes extremos los pesos entre regiones distintas
son casi cero, y una A definida positiva en teoría puede ser singular en la práctica.
"""

import numpy as np
import pytest
from scipy.sparse import csr_array

from contratos.sistema import LinearSystem
from tests.apoyo.sistemas_3d import (
    borde_del_cubo,
    caso_poisson,
    caso_tumor_esferico,
    construir_caso,
    es_spd_en_la_practica,
    esfera_binaria,
    sistema_fx01,
    sistema_fx02,
    valores_propios_extremos,
)


@pytest.mark.parametrize(
    "construir",
    [
        sistema_fx01,
        sistema_fx02,
        lambda: caso_poisson(4).sistema,
        lambda: caso_tumor_esferico(lado=8).sistema,
        lambda: caso_tumor_esferico(lado=12).sistema,
        lambda: caso_tumor_esferico(lado=24).sistema,
    ],
    ids=["FX-01", "FX-02", "Poisson-4", "esfera-8", "esfera-12", "esfera-24"],
)
def test_los_sistemas_de_las_pruebas_y_del_experimento_son_spd(construir) -> None:
    assert es_spd_en_la_practica(construir())


@pytest.mark.parametrize("beta", [90.0, 300.0, 700.0])
def test_contraste_extremo_con_semillas_en_cada_region_sigue_siendo_spd(beta: float) -> None:
    # Intensidades 0 y 1: el peso a través del borde es e^(-beta), hasta 1e-304 con 700.
    # Como la esfera tiene su propia semilla, ninguna región queda aislada.
    volumen, tumor = esfera_binaria(8)
    sistema = construir_caso(volumen, tumor, borde_del_cubo(8), beta=beta).sistema
    assert es_spd_en_la_practica(sistema)
    menor, _ = valores_propios_extremos(sistema)
    assert menor > 0.5


def test_region_sin_semilla_con_contraste_extremo_no_es_spd_en_la_practica() -> None:
    # Control negativo: la esfera brillante no tiene semilla y solo se une al resto por
    # pesos e^(-90) ~ 1e-39. En teoría A es definida positiva; en la práctica su menor
    # valor propio queda al nivel del redondeo y la comprobación debe rechazarla.
    volumen, _ = esfera_binaria(8)
    borde = borde_del_cubo(8)
    tumor = np.zeros_like(borde)
    tumor[0] = True
    sistema = construir_caso(volumen, tumor, borde & ~tumor, beta=90.0).sistema
    menor, mayor = valores_propios_extremos(sistema)
    assert menor < 1e-12 * mayor
    assert not es_spd_en_la_practica(sistema)


def test_matriz_no_simetrica_no_es_spd() -> None:
    a = np.array([[2.0, -1.0], [0.0, 2.0]])
    assert not es_spd_en_la_practica(LinearSystem(A=csr_array(a), b=np.zeros(2)))
