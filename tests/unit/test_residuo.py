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
    assert norma_euclidea(v) == pytest.approx(float(np.linalg.norm(v)), rel=1e-14, abs=0)


def test_valores_diminutos_no_se_pierden_como_cero() -> None:
    # Cada cuadrado (1e-340) es menor que el menor número representable: la fórmula
    # directa da 0. La escalada da el valor correcto, 1e-170 * raíz de 4 = 2e-170.
    v = np.full(4, 1e-170)
    assert float(np.linalg.norm(v)) == 0.0
    assert norma_euclidea(v) == pytest.approx(2e-170, rel=1e-14, abs=0)


def test_valores_enormes_no_desbordan_a_infinito() -> None:
    # Cada cuadrado (1e400) desborda: la fórmula directa da infinito.
    v = np.full(4, 1e200)
    with np.errstate(over="ignore"):
        assert float(np.linalg.norm(v)) == float("inf")
    assert norma_euclidea(v) == pytest.approx(2e200, rel=1e-14, abs=0)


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
    assert norma_residuo(sistema, np.zeros(4)) == pytest.approx(2e-170, rel=1e-14, abs=0)
    assert umbral_parada(sistema, rtol=1e-6, atol=1e-300) == pytest.approx(2e-176, rel=1e-14, abs=0)


def test_sor_no_declara_convergencia_falsa_con_residuo_diminuto() -> None:
    # Con la norma directa, ||b|| y r0 darían 0 <= tau = 1e-300 y SOR "convergería" en 0
    # barridos devolviendo x = 0, aunque el residuo real (2e-170) es mucho mayor que tau.
    b = np.full(4, 1e-170)
    config = SolverConfig(method=SolverMethod.SOR, omega=1.0, rtol=1e-6, atol=1e-300)
    resultado = resolver_sor(identidad(b), config)
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.iterations == 1
    assert resultado.initial_residual == pytest.approx(2e-170, rel=1e-14, abs=0)
    assert resultado.solution is not None
    np.testing.assert_array_equal(resultado.solution, b)


def test_sor_no_declara_fallo_falso_con_valores_enormes() -> None:
    # Con la norma directa, r0 desbordaría a infinito y SOR reportaría un fallo numérico.
    b = np.full(4, 1e200)
    config = SolverConfig(method=SolverMethod.SOR, omega=1.0)
    resultado = resolver_sor(identidad(b), config)
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.initial_residual == pytest.approx(2e200, rel=1e-14, abs=0)
    assert resultado.stopping_threshold == pytest.approx(2e194, rel=1e-14, abs=0)
    assert resultado.solution is not None
    np.testing.assert_array_equal(resultado.solution, b)


def test_mt_aud06_umbral_representable_aunque_la_norma_de_b_desborde() -> None:
    # Auditoría R2 del PR #15: con diagonal 1.3e308, ||b|| = 1.3e308 * raíz de 2 = 1.84e308
    # no cabe en float64, pero rtol * ||b|| = 1.84e302 sí. Antes se rechazaba la
    # configuración; ahora el umbral se calcula escalado.
    d = 1.3e308
    sistema = LinearSystem(A=csr_array(np.diag([d, d])), b=np.array([d, d]))
    with np.errstate(over="ignore"):
        assert not np.isfinite(norma_euclidea(sistema.b))
    esperado = 1e-6 * 1.3e308 * np.sqrt(2.0)
    assert umbral_parada(sistema, rtol=1e-6, atol=1e-10) == pytest.approx(
        esperado, rel=1e-14, abs=0
    )


def test_mt_aud06_sor_resuelve_desde_un_x0_dado() -> None:
    d = 1.3e308
    sistema = LinearSystem(A=csr_array(np.diag([d, d])), b=np.array([d, d]))
    config = SolverConfig(method=SolverMethod.SOR, omega=1.0, x0=np.array([0.5, 0.5]))
    resultado = resolver_sor(sistema, config)
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.stopping_threshold == pytest.approx(1.3e302 * np.sqrt(2.0), rel=1e-14, abs=0)
    assert resultado.solution is not None
    np.testing.assert_array_equal(resultado.solution, [1.0, 1.0])


def test_mt_aud06_limite_documentado_con_x0_cero() -> None:
    # Con x0 = 0 el residuo inicial es ||b||, que no cabe en float64: no se puede registrar
    # un r0 finito y la ejecución termina como fallo numérico del residuo inicial, no como
    # configuración inválida ni como convergencia falsa.
    d = 1.3e308
    sistema = LinearSystem(A=csr_array(np.diag([d, d])), b=np.array([d, d]))
    resultado = resolver_sor(sistema, SolverConfig(method=SolverMethod.SOR, omega=1.0))
    assert resultado.status == SolverStatus.NUMERICAL_FAILURE
    assert resultado.failure_code == "NONFINITE_INITIAL_RESIDUAL"
    assert resultado.residual_history == ()
    assert resultado.solution is None


def test_umbral_con_x0_cero_usa_el_mismo_valor_que_el_residuo_inicial() -> None:
    # Coherencia AUD02: con inicialización cero, tau = max(atol, rtol * r0) exactamente.
    b = np.random.default_rng(5).normal(size=50) * 1e150
    sistema = identidad(b)
    r0 = norma_residuo(sistema, np.zeros(50))
    assert umbral_parada(sistema, rtol=1e-6, atol=1e-10) == max(1e-10, 1e-6 * r0)
