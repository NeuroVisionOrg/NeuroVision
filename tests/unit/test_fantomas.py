"""Fantoma FX-05 (3D) y su versión 2D, usados para medir SOR por tamaño (PF-02)."""

import numpy as np
import pytest
from scipy.sparse.linalg import spsolve

from capa_4_metodos.api_publica import resolver_sor
from contratos.resultados import SolverStatus
from contratos.solver import SolverConfig, SolverMethod
from tests.apoyo.sistemas_3d import (
    caso_fantoma_2d,
    caso_fantoma_fx05_variante,
    es_spd_en_la_practica,
)


def test_variante_fx05_8_tiene_ocho_semillas_centrales() -> None:
    caso = caso_fantoma_fx05_variante(8)
    assert caso.forma == (8, 8, 8)
    # 512 vóxeles - 296 de las caras (fondo) - 8 del cubo central (tumor) = 208 incógnitas.
    assert int(caso.semillas_fondo.sum()) == 8**3 - 6**3
    assert int(caso.semillas_tumor.sum()) == 8
    assert caso.sistema.n == 208
    assert not np.any(caso.semillas_tumor & caso.semillas_fondo)


def test_fantoma_2d_32_tiene_una_sola_capa_y_cuatro_vecinos() -> None:
    caso = caso_fantoma_2d(32)
    assert caso.forma == (1, 32, 32)
    assert int(caso.semillas_fondo.sum()) == 32 * 32 - 30 * 30
    assert caso.sistema.n == 30 * 30 - 4
    # Cada fila de A tiene la diagonal y como mucho 4 vecinos.
    filas = np.diff(caso.sistema.A.indptr)
    assert filas.max() == 5


@pytest.mark.parametrize("lado", [6, 10, 4])
def test_lados_no_validos_se_rechazan(lado: int) -> None:
    with pytest.raises(ValueError, match="lado"):
        caso_fantoma_fx05_variante(lado)
    with pytest.raises(ValueError, match="lado"):
        caso_fantoma_2d(lado)


@pytest.mark.parametrize(
    "construir",
    [
        lambda: caso_fantoma_fx05_variante(8),
        lambda: caso_fantoma_fx05_variante(16),
        lambda: caso_fantoma_2d(32),
    ],
    ids=["FX-05-8", "FX-05-16", "2D-32"],
)
def test_los_fantomas_son_spd(construir) -> None:
    assert es_spd_en_la_practica(construir().sistema)


def test_fx05_resuelto_con_sor_marca_el_centro_y_respeta_el_fondo() -> None:
    caso = caso_fantoma_fx05_variante(8)
    resultado = resolver_sor(caso.sistema, SolverConfig(method=SolverMethod.SOR, omega=1.8))
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.solution is not None
    probabilidad = caso.reconstruir(resultado.solution)
    mascara = probabilidad >= 0.5
    assert mascara[3:5, 3:5, 3:5].all()
    assert not mascara[caso.semillas_fondo].any()


@pytest.mark.parametrize(
    "construir",
    [lambda: caso_fantoma_fx05_variante(8), lambda: caso_fantoma_2d(32)],
    ids=["FX-05-V3D-8", "FX-05-V2D-32"],
)
def test_mascara_completa_contra_referencia_independiente(construir) -> None:
    caso = construir()
    sistema = caso.sistema

    resultado = resolver_sor(
        sistema,
        SolverConfig(method=SolverMethod.SOR, omega=1.8),
    )

    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.solution is not None

    referencia = np.asarray(spsolve(sistema.A.tocsc(), sistema.b), dtype=np.float64)

    actual = caso.reconstruir(resultado.solution) >= 0.5
    esperado = caso.reconstruir(referencia) >= 0.5

    np.testing.assert_array_equal(actual, esperado)
    assert np.max(np.abs(resultado.solution - referencia)) < 1e-4
