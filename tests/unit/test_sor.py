"""Pruebas MT-01 a MT-07 de resolver_sor (plan de pruebas y devolución R1, sección 5)."""

import numpy as np
import pytest
from scipy.sparse import csr_array
from scipy.sparse.linalg import spsolve

import capa_4_metodos.sor as modulo_sor
from capa_4_metodos.api_publica import resolver_sor
from capa_4_metodos.sor import (
    FALLO_ITERADO,
    FALLO_RESIDUO,
    FALLO_RESIDUO_INICIAL,
    aplicar_barrido,
)
from contratos.resultados import SolverResult, SolverStatus
from contratos.sistema import LinearSystem
from contratos.solver import InvalidSolverConfigError, SolverConfig, SolverMethod
from tests.apoyo.sistemas_3d import (
    caso_poisson,
    caso_tumor_esferico,
    construir_caso,
    sistema_fx01,
    sistema_fx02,
)

X_FX01 = np.array([1 / 3, 2 / 3])
X_FX02 = np.array([1 / 6] * 4 + [5 / 6] * 4)


def configuracion(
    omega: float = 1.2,
    max_iterations: int = 2000,
    x0: np.ndarray | None = None,
    rtol: float = 1e-6,
    atol: float = 1e-10,
) -> SolverConfig:
    """Parámetros de prueba del plan: omega 1.2, rtol 1e-6, atol 1e-10, 2000 barridos."""
    return SolverConfig(
        method=SolverMethod.SOR,
        omega=omega,
        rtol=rtol,
        atol=atol,
        max_iterations=max_iterations,
        x0=x0,
    )


def sistema_divergente() -> LinearSystem:
    """Diagonal positiva pero no definida positiva: SOR diverge hasta desbordar."""
    return LinearSystem(A=csr_array(np.array([[1.0, 3.0], [3.0, 1.0]])), b=np.ones(2))


def copias(sistema: LinearSystem) -> list[np.ndarray]:
    return [arr.copy() for arr in (sistema.A.data, sistema.A.indices, sistema.A.indptr, sistema.b)]


def assert_sin_mutacion(sistema: LinearSystem, previas: list[np.ndarray]) -> None:
    actuales = (sistema.A.data, sistema.A.indices, sistema.A.indptr, sistema.b)
    for previa, actual in zip(previas, actuales, strict=True):
        np.testing.assert_array_equal(previa, actual)


def assert_evidencia_coherente(resultado: SolverResult, config: SolverConfig) -> None:
    assert resultado.sweeps == resultado.iterations
    assert len(resultado.residual_history) == resultado.iterations + 1
    assert resultado.initial_residual == resultado.residual_history[0]
    assert resultado.final_residual == resultado.residual_history[-1]
    assert all(np.isfinite(resultado.residual_history))
    assert np.isfinite(resultado.elapsed_seconds)
    assert resultado.elapsed_seconds >= 0
    reportado = (resultado.omega_used, resultado.rtol, resultado.atol, resultado.max_iterations)
    assert reportado == (config.omega, config.rtol, config.atol, config.max_iterations)


# MT-01: exactitud en los dos sistemas analíticos


@pytest.mark.parametrize(
    ("construir", "exacta", "tau"),
    [(sistema_fx01, X_FX01, 1e-6), (sistema_fx02, X_FX02, 2e-6)],
    ids=["FX-01", "FX-02"],
)
def test_mt01_sistemas_analiticos(construir, exacta: np.ndarray, tau: float) -> None:
    sistema = construir()
    resultado = resolver_sor(sistema, configuracion())
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.solution is not None
    assert resultado.solution.dtype == np.float64
    assert np.all(np.isfinite(resultado.solution))
    assert resultado.stopping_threshold == pytest.approx(tau)
    assert np.linalg.norm(sistema.b - sistema.A @ resultado.solution) <= tau
    assert np.max(np.abs(resultado.solution - exacta)) <= 1e-6


def test_mt01_fx02_coincide_con_el_generador_del_modelo() -> None:
    volumen = np.zeros((4, 2, 2), dtype=np.float32)
    volumen[2:] = 1.0
    fondo = np.zeros((4, 2, 2), dtype=np.bool_)
    fondo[0] = True
    tumor = np.zeros_like(fondo)
    tumor[3] = True
    generado = construir_caso(volumen, tumor, fondo, beta=float(np.log(4.0))).sistema
    np.testing.assert_allclose(generado.A.toarray(), sistema_fx02().A.toarray(), atol=1e-15)
    np.testing.assert_allclose(generado.b, sistema_fx02().b, atol=1e-15)


def test_mt01_poisson_3d_contra_referencia_spsolve() -> None:
    # Poisson 3D con m=4 (n=64). Su menor valor propio es 6(1 - cos(pi/5)) ~ 1.15, así que
    # el error cumple ||x - x*|| <= ||r|| / 1.15. Con rtol=1e-10 y ||b||=4 el error es
    # menor que 4e-10; la tolerancia 1e-8 deja un margen de 25 veces.
    sistema = caso_poisson(4).sistema
    resultado = resolver_sor(sistema, configuracion(omega=1.5, rtol=1e-10))
    referencia = spsolve(sistema.A.tocsc(), sistema.b)
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.solution is not None
    np.testing.assert_allclose(resultado.solution, referencia, rtol=0, atol=1e-8)


# MT-02: orden secuencial del barrido


def test_mt02_un_barrido_desde_cero() -> None:
    # x1 = 1.2 * (0 + 0) / 2 = 0 ; x2 = 1.2 * (1 + 0) / 2 = 0.6
    np.testing.assert_allclose(aplicar_barrido(sistema_fx01(), np.zeros(2), 1.2), [0.0, 0.6])
    resultado = resolver_sor(sistema_fx01(), configuracion(max_iterations=1))
    assert resultado.residual_history[1] == pytest.approx(0.632455532, abs=1e-9)
    assert resultado.status == SolverStatus.MAX_ITERATIONS
    assert resultado.solution is None


def test_mt02_un_barrido_desde_x0_no_nulo_usa_el_valor_ya_actualizado() -> None:
    # x1 = -0.2*0.1 + 1.2*(0 + 0.4)/2 = 0.22 ; x2 = -0.2*0.4 + 1.2*(1 + 0.22)/2 = 0.652
    x0 = np.array([0.1, 0.4])
    np.testing.assert_allclose(aplicar_barrido(sistema_fx01(), x0, 1.2), [0.22, 0.652])
    np.testing.assert_array_equal(x0, [0.1, 0.4])


# MT-03: configuración e inputs inválidos


@pytest.mark.parametrize(
    "opciones",
    [
        {"omega": 0.0},
        {"omega": 2.0},
        {"omega": -0.5},
        {"omega": float("nan")},
        {"omega": float("inf")},
        {"rtol": -1e-6},
        {"atol": -1e-10},
        {"rtol": float("nan")},
        {"atol": float("inf")},
        {"rtol": 0.0, "atol": 0.0},
        {"max_iterations": 0},
        {"max_iterations": -5},
        {"max_iterations": 2.5},
        {"max_iterations": True},
        {"x0": np.array([0, 0])},
        {"x0": np.array([0.0, float("nan")])},
        {"x0": np.zeros((2, 1))},
    ],
    ids=[
        "omega-0",
        "omega-2",
        "omega-negativo",
        "omega-nan",
        "omega-inf",
        "rtol-negativo",
        "atol-negativo",
        "rtol-nan",
        "atol-inf",
        "tolerancias-cero",
        "max-0",
        "max-negativo",
        "max-no-entero",
        "max-booleano",
        "x0-entero",
        "x0-no-finito",
        "x0-forma-2d",
    ],
)
def test_mt03_configuracion_invalida_se_rechaza(opciones: dict[str, object]) -> None:
    parametros: dict[str, object] = {
        "method": SolverMethod.SOR,
        "omega": 1.2,
        "rtol": 1e-6,
        "atol": 1e-10,
        "max_iterations": 2000,
    }
    parametros.update(opciones)
    with pytest.raises(InvalidSolverConfigError):
        SolverConfig(**parametros)


def test_mt03_x0_de_longitud_incorrecta_se_rechaza_antes_de_barrer() -> None:
    with pytest.raises(InvalidSolverConfigError):
        resolver_sor(sistema_fx01(), configuracion(x0=np.zeros(3)))


def test_mt03_umbral_efectivo_cero_se_rechaza_antes_de_barrer() -> None:
    sistema = LinearSystem(A=sistema_fx01().A, b=np.zeros(2))
    with pytest.raises(InvalidSolverConfigError):
        resolver_sor(sistema, configuracion(atol=0.0))


def test_mt03_matriz_con_diagonal_cero_no_llega_al_solver() -> None:
    with pytest.raises(ValueError, match="diagonal"):
        LinearSystem(A=csr_array(np.array([[0.0, 1.0], [1.0, 2.0]])), b=np.zeros(2))


# MT-04: convergencia inicial y en el último barrido


def test_mt04_x0_exacto_converge_sin_barridos() -> None:
    resultado = resolver_sor(sistema_fx01(), configuracion(x0=X_FX01.copy()))
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.iterations == resultado.sweeps == 0
    assert len(resultado.residual_history) == 1


def test_mt04_b_cero_con_atol_positivo_converge_desde_r0() -> None:
    sistema = LinearSystem(A=sistema_fx01().A, b=np.zeros(2))
    resultado = resolver_sor(sistema, configuracion())
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.iterations == 0
    assert resultado.residual_history == (0.0,)


def test_mt04_converge_justo_en_el_ultimo_barrido_permitido() -> None:
    sistema = LinearSystem(A=csr_array(np.array([[2.0]])), b=np.array([2.0]))
    resultado = resolver_sor(sistema, configuracion(omega=1.0, max_iterations=1))
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.solution is not None
    np.testing.assert_array_equal(resultado.solution, [1.0])
    assert resultado.residual_history == (2.0, 0.0)


# MT-05: máximo de iteraciones


@pytest.mark.parametrize("construir", [sistema_fx01, sistema_fx02], ids=["FX-01", "FX-02"])
def test_mt05_limite_de_un_barrido(construir) -> None:
    resultado = resolver_sor(construir(), configuracion(max_iterations=1))
    assert resultado.status == SolverStatus.MAX_ITERATIONS
    assert resultado.solution is None
    assert resultado.iterations == 1
    assert len(resultado.residual_history) == 2
    assert all(np.isfinite(resultado.residual_history))
    assert resultado.final_residual is not None
    assert resultado.final_residual > resultado.stopping_threshold


# MT-06: fallo numérico controlado


def test_mt06_fallo_real_en_el_residuo_inicial() -> None:
    # Fallo aritmético real: A @ x0 desborda a infinito.
    sistema = LinearSystem(A=csr_array(np.diag([1e308, 1e308])), b=np.zeros(2))
    resultado = resolver_sor(sistema, configuracion(x0=np.full(2, 10.0)))
    assert resultado.status == SolverStatus.NUMERICAL_FAILURE
    assert resultado.failure_code == FALLO_RESIDUO_INICIAL
    assert resultado.solution is None
    assert resultado.iterations == resultado.sweeps == 0
    assert resultado.residual_history == ()
    assert resultado.initial_residual is None
    assert resultado.final_residual is None
    assert resultado.failed_at_sweep is None


def test_mt06_fallo_real_despues_de_varios_barridos() -> None:
    # Fallo aritmético real: con A no definida positiva, SOR diverge; tras varios barridos
    # evaluados, una actualización de x se desborda. La norma escalada del residuo ya no
    # desborda antes de tiempo, así que el primer valor no finito aparece en el iterado.
    resultado = resolver_sor(sistema_divergente(), configuracion(omega=1.9, max_iterations=5000))
    assert resultado.status == SolverStatus.NUMERICAL_FAILURE
    assert resultado.failure_code == FALLO_ITERADO
    assert resultado.solution is None
    assert resultado.iterations > 1
    assert resultado.failed_at_sweep == resultado.iterations + 1
    assert len(resultado.residual_history) == resultado.iterations + 1
    assert all(np.isfinite(resultado.residual_history))


def test_mt06_fallo_real_del_residuo_con_iterados_finitos() -> None:
    # Fallo aritmético real: A = [[1, 1e300], [1, 1]], b = [0, 1], omega = 1.
    # Barrido 1: x = (0, 1), residuo 1e300. Barrido 2: x = (-1e300, 1e300), ambos finitos,
    # pero la fila 1 de A x vale -1e300 + 1e300 * 1e300, que desborda a infinito.
    sistema = LinearSystem(
        A=csr_array(np.array([[1.0, 1e300], [1.0, 1.0]])), b=np.array([0.0, 1.0])
    )
    resultado = resolver_sor(sistema, configuracion(omega=1.0, max_iterations=50))
    assert resultado.status == SolverStatus.NUMERICAL_FAILURE
    assert resultado.failure_code == FALLO_RESIDUO
    assert resultado.solution is None
    assert resultado.iterations == resultado.sweeps == 1
    assert resultado.residual_history == (1.0, 1e300)
    assert resultado.failed_at_sweep == 2


def test_mt06_fallo_real_por_actualizacion_no_finita() -> None:
    # Fallo aritmético real: r0 = ||b|| = 1e10 es finito, pero la primera actualización
    # vale 1.2 * 1e10 / 1e-300, que desborda a infinito dentro del barrido.
    sistema = LinearSystem(A=csr_array(np.diag([1e-300, 1.0])), b=np.array([1e10, 1.0]))
    resultado = resolver_sor(sistema, configuracion())
    assert resultado.status == SolverStatus.NUMERICAL_FAILURE
    assert resultado.failure_code == FALLO_ITERADO
    assert resultado.solution is None
    assert resultado.iterations == resultado.sweeps == 0
    assert resultado.residual_history == (pytest.approx(1e10),)
    assert resultado.failed_at_sweep == 1
    with pytest.raises(ArithmeticError):
        aplicar_barrido(sistema, np.zeros(2), 1.2)


def test_mt06_fallo_del_residuo_despues_de_un_barrido_con_un_doble(monkeypatch) -> None:
    # Rama de diagnóstico probada con un doble: el residuo inicial es real y el residuo
    # tras el segundo barrido se sustituye por infinito.
    original = modulo_sor.norma_residuo
    llamadas = {"n": 0}

    def residuo_con_fallo(sistema: LinearSystem, x: np.ndarray) -> float:
        llamadas["n"] += 1
        return float("inf") if llamadas["n"] == 3 else original(sistema, x)

    monkeypatch.setattr(modulo_sor, "norma_residuo", residuo_con_fallo)
    resultado = resolver_sor(sistema_fx02(), configuracion())
    assert resultado.status == SolverStatus.NUMERICAL_FAILURE
    assert resultado.failure_code == FALLO_RESIDUO
    assert resultado.solution is None
    assert resultado.iterations == resultado.sweeps == 1
    assert len(resultado.residual_history) == 2
    assert resultado.failed_at_sweep == 2


def test_mt_aud05_sin_desbordamiento_intermedio_en_la_actualizacion() -> None:
    # Auditoría R2 del PR #15: A = [1e308], b = [1.2e308], x0 = [1], omega = 1.8.
    # Multiplicar omega * (b - suma) antes de dividir daba 2.16e308, que desborda, aunque
    # la actualización real es -0.8 * 1 + 1.8 * 1.2 = 1.36. La solución exacta es 1.2.
    sistema = LinearSystem(A=csr_array(np.array([[1e308]])), b=np.array([1.2e308]))
    x0 = np.array([1.0])
    np.testing.assert_allclose(aplicar_barrido(sistema, x0, 1.8), [1.36], rtol=1e-15, atol=0)
    resultado = resolver_sor(sistema, configuracion(omega=1.8, x0=x0))
    assert resultado.status == SolverStatus.CONVERGED
    assert resultado.failure_code is None
    assert resultado.solution is not None
    np.testing.assert_allclose(resultado.solution, [1.2], rtol=1e-5, atol=0)


# MT-07: no mutación, evidencia y coherencia


@pytest.mark.parametrize(
    ("max_iterations", "estado"),
    [(2000, SolverStatus.CONVERGED), (2, SolverStatus.MAX_ITERATIONS)],
    ids=["convergencia", "no-convergencia"],
)
def test_mt07_no_muta_entradas_y_la_evidencia_es_coherente(
    max_iterations: int, estado: SolverStatus
) -> None:
    sistema = caso_tumor_esferico(lado=8).sistema
    previas = copias(sistema)
    x0 = np.full(sistema.n, 0.5)
    config = configuracion(omega=1.5, max_iterations=max_iterations, x0=x0)
    resultado = resolver_sor(sistema, config)
    assert resultado.status == estado
    assert_sin_mutacion(sistema, previas)
    np.testing.assert_array_equal(x0, np.full(sistema.n, 0.5))
    assert_evidencia_coherente(resultado, config)
    assert resultado.initialization == "provided"
    if estado == SolverStatus.CONVERGED:
        assert resultado.solution is not None
        assert resultado.solution.shape == (sistema.n,)
        assert np.all(np.isfinite(resultado.solution))
        directo = np.linalg.norm(sistema.b - sistema.A @ resultado.solution)
        assert resultado.final_residual == pytest.approx(directo, rel=1e-12)
    else:
        assert resultado.solution is None


def test_mt07_no_muta_entradas_cuando_falla() -> None:
    sistema = sistema_divergente()
    previas = copias(sistema)
    resultado = resolver_sor(sistema, configuracion(omega=1.9, max_iterations=5000))
    assert resultado.status == SolverStatus.NUMERICAL_FAILURE
    assert_sin_mutacion(sistema, previas)
    assert resultado.initialization == "zero"
    assert resultado.method == SolverMethod.SOR
