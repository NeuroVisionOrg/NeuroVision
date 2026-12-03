"""Norma escalada del residuo (hallazgo de la auditoría R2: desbordamiento y subdesbordamiento)."""

import numpy as np
import pytest
from scipy.sparse import csr_array

from capa_4_metodos.api_publica import resolver_sor
from capa_4_metodos.residuo import norma_euclidea, norma_residuo, umbral_parada
from contratos.resultados import SolverStatus
from contratos.sistema import LinearSystem
from contratos.solver import SolverConfig, SolverMethod


def identidad(b: np.ndarray) -> LinearSystem:
    return LinearSystem(A=csr_array(np.eye(b.size)), b=b)


def test_coincide_con_la_norma_de_numpy_en_valores_normales() -> None:
    v = np.random.default_rng(3).normal(size=500)
    assert norma_euclidea(v) == pytest.approx(float(np.linalg.norm(v)), rel=1e-14)


def test_valores_diminutos_no_se_pierden_como_cero() -> None:
    # Cada cuadrado (1e-340) es menor que el menor número representable: la fórmula
    # directa da 0. La escalada da el valor correcto, 1e-170 * raíz de 4 = 2e-170.
    v = np.full(4, 1e-170)
    assert float(np.linalg.norm(v)) == 0.0
    assert norma_euclidea(v) == pytest.approx(2e-170, rel=1e-14)


def test_valores_enormes_no_desbordan_a_infinito() -> None:
    # Cada cuadrado (1e400) desborda: la fórmula directa da infinito.
    v = np.full(4, 1e200)
    with np.errstate(over="ignore"):
        assert float(np.linalg.norm(v)) == float("inf")
    assert norma_euclidea(v) == pytest.approx(2e200, rel=1e-14)


@pytest.mark.parametrize(
    ("v", "esperado"),
    [
        (np.zeros(3), 0.0),
        (np.array([], dtype=np.float64), 0.0),
        (np.array([3.0, -4.0]), 5.0),
    ],
    ids=["ceros", "vacio", "tres-cuatro-cinco"],
)
def test_casos_exactos(v: np.ndarray, esperado: float) -> None:
    assert norma_euclidea(v) == esperado


@pytest.mark.parametrize("malo", [float("inf"), -float("inf"), float("nan")])
def test_un_valor_no_finito_da_norma_no_finita(malo: float) -> None:
    assert not np.isfinite(norma_euclidea(np.array([1.0, malo, 2.0])))


def test_residuo_y_umbral_usan_la_norma_escalada() -> None:
    sistema = identidad(np.full(4, 1e-170))
    assert norma_residuo(sistema, np.zeros(4)) == pytest.approx(2e-170, rel=1e-14)
    assert umbral_parada(sistema, rtol=1e-6, atol=1e-300) == pytest.approx(2e-176, rel=1e-14)


def test_sor_no_declara_convergencia_falsa_con_residuo_diminuto() -> None:
    # Con la norma directa, ||b|| y r0 darían 0 <= tau = 1e-300 y SOR "convergería" en 0
    # barridos devolviendo x = 0, aunque el residuo real (2e-170) es mucho mayor que tau.
    b = np.full(4, 1e-170)
    config = SolverConfig(method=SolverMethod.SOR, omega=1.0, rtol=1e-6, atol=1e-300)
    resultado = resolver_sor(identidad(b), config)
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.iterations == 1
    assert resultado.initial_residual == pytest.approx(2e-170, rel=1e-14)
    assert resultado.solution is not None
    np.testing.assert_array_equal(resultado.solution, b)


def test_sor_no_declara_fallo_falso_con_valores_enormes() -> None:
    # Con la norma directa, r0 desbordaría a infinito y SOR reportaría un fallo numérico.
    b = np.full(4, 1e200)
    config = SolverConfig(method=SolverMethod.SOR, omega=1.0)
    resultado = resolver_sor(identidad(b), config)
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.initial_residual == pytest.approx(2e200, rel=1e-14)
    assert resultado.stopping_threshold == pytest.approx(2e194, rel=1e-14)
    assert resultado.solution is not None
    np.testing.assert_array_equal(resultado.solution, b)
