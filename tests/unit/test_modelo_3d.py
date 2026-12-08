"""Propiedades del sistema Random Walker 3D descritas en docs/modelo_matematico.md."""

import numpy as np
import pytest
from scipy.sparse import csr_array
from scipy.sparse.linalg import spsolve

from capa_4_metodos.residuo import es_finito, norma_residuo, umbral_parada
from contratos.sistema import LinearSystem
from contratos.solver import InvalidSolverConfigError, SolverConfig, SolverMethod
from tests.apoyo.sistemas_3d import (
    caso_poisson,
    caso_tumor_esferico,
    laplaciano_3d,
    normalizar_min_max,
)

A_FX01 = csr_array(np.array([[2.0, -1.0], [-1.0, 2.0]]))
# Volumen de prueba de forma (1, 1, 2) con intensidades [0, 1]: una sola arista.
VOLUMEN_DOS_VOXELES = np.array([[[0.0, 1.0]]], dtype=np.float32)


@pytest.fixture(scope="module")
def caso_tumor():
    return caso_tumor_esferico(lado=10)


def test_matriz_es_simetrica_y_dispersa(caso_tumor) -> None:
    a = caso_tumor.sistema.A
    assert abs(a - a.T).max() < 1e-14
    assert a.nnz <= 7 * caso_tumor.sistema.n


def test_matriz_es_m_matriz_diagonal_dominante(caso_tumor) -> None:
    a = caso_tumor.sistema.A
    diagonal = a.diagonal()
    fuera = a.tocoo()
    fuera_diagonal = fuera.data[fuera.row != fuera.col]
    assert np.all(fuera_diagonal <= 0)
    suma_fuera = np.asarray(abs(a).sum(axis=1)).ravel() - diagonal
    assert np.all(diagonal >= suma_fuera - 1e-12)
    assert np.any(diagonal > suma_fuera + 1e-9)


def test_matriz_es_definida_positiva(caso_tumor) -> None:
    densa = caso_tumor.sistema.A.toarray()
    assert np.linalg.eigvalsh(densa).min() > 0


def test_poisson_tiene_estencil_de_siete_puntos() -> None:
    caso = caso_poisson(4)
    a = caso.sistema.A
    assert caso.sistema.n == 64
    np.testing.assert_allclose(a.diagonal(), 6.0)


def test_probabilidades_quedan_entre_cero_y_uno(caso_tumor) -> None:
    x = spsolve(caso_tumor.sistema.A.tocsc(), caso_tumor.sistema.b)
    assert x.min() >= -1e-12
    assert x.max() <= 1 + 1e-12
    volumen = caso_tumor.reconstruir(np.asarray(x))
    assert volumen.shape == (10, 10, 10)
    centro = volumen[5, 5, 5]
    assert centro == pytest.approx(1.0)


def test_normalizacion_min_max_y_beta_negativo() -> None:
    volumen = np.array([[[10.0, 20.0], [30.0, 50.0]]], dtype=np.float32)
    g = normalizar_min_max(volumen)
    assert g.min() == 0.0
    assert g.max() == 1.0
    np.testing.assert_array_equal(normalizar_min_max(np.ones((2, 2, 2), np.float32)), 0.0)
    with pytest.raises(ValueError, match="beta"):
        caso_tumor_esferico(lado=8, beta=-1.0)


def test_r1_t01_residuo_y_umbral_del_caso_base() -> None:
    sistema = LinearSystem(
        A=csr_array(np.array([[2.0, -1.0], [-1.0, 2.0]])),
        b=np.array([0.0, 1.0]),
    )
    assert norma_residuo(sistema, np.array([1 / 3, 2 / 3])) == pytest.approx(0, abs=1e-15)
    assert norma_residuo(sistema, np.zeros(2)) == 1.0
    assert umbral_parada(sistema, rtol=1e-6, atol=1e-10) == pytest.approx(1e-6)
    with pytest.raises(ValueError, match="incógnita"):
        norma_residuo(sistema, np.zeros(3))


# NV-MT-006-R1-01: residuo, umbral efectivo y finitud


@pytest.mark.parametrize(
    ("rtol", "atol", "esperado"),
    [(1e-6, 1e-10, 1e-6), (1e-6, 1e-3, 1e-3)],
    ids=["R1-T02-domina-rtol", "R1-T02-domina-atol"],
)
def test_r1_t02_umbral_toma_el_mayor_de_atol_y_rtol(
    rtol: float, atol: float, esperado: float
) -> None:
    sistema = LinearSystem(A=A_FX01, b=np.array([0.0, 1.0]))
    assert umbral_parada(sistema, rtol=rtol, atol=atol) == pytest.approx(esperado)


def test_r1_t03_b_cero_usa_atol_sin_dividir_por_la_norma() -> None:
    sistema = LinearSystem(A=A_FX01, b=np.zeros(2))
    assert umbral_parada(sistema, rtol=1e-6, atol=1e-10) == pytest.approx(1e-10)
    assert norma_residuo(sistema, np.zeros(2)) == 0.0


def test_r1_t04_umbral_cero_lo_rechaza_la_configuracion() -> None:
    sistema = LinearSystem(A=A_FX01, b=np.zeros(2))
    tau = umbral_parada(sistema, rtol=1e-6, atol=0.0)
    assert tau == 0.0
    config = SolverConfig(method=SolverMethod.SOR, omega=1.2, rtol=1e-6, atol=0.0)
    with pytest.raises(InvalidSolverConfigError):
        config.validar_para_sistema(sistema, tau)


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (0.0, True),
        (3.5, True),
        (float("nan"), False),
        (float("inf"), False),
        (-float("inf"), False),
    ],
    ids=["cero", "positivo", "nan", "mas-inf", "menos-inf"],
)
def test_r1_t05_es_finito(valor: float, esperado: bool) -> None:
    assert es_finito(valor) is esperado


# NV-MT-006-R1-02: pesos positivos y rechazo de subdesbordamiento en el generador


def test_r1_t06_beta_cero_da_peso_uno() -> None:
    laplaciano = laplaciano_3d(VOLUMEN_DOS_VOXELES, beta=0.0).toarray()
    np.testing.assert_array_equal(laplaciano, [[1.0, -1.0], [-1.0, 1.0]])
    np.testing.assert_array_equal(laplaciano, laplaciano.T)


def test_r1_t07_beta_ln4_da_peso_un_cuarto() -> None:
    laplaciano = laplaciano_3d(VOLUMEN_DOS_VOXELES, beta=float(np.log(4.0))).toarray()
    # exp(-ln(4) * 1^2) = 1/4; tolerancia de redondeo float64 de unos pocos ulp.
    np.testing.assert_allclose(laplaciano, [[0.25, -0.25], [-0.25, 0.25]], rtol=0, atol=1e-15)
    assert -laplaciano[0, 1] > 0
    assert -laplaciano[1, 0] > 0


def test_r1_t08_peso_que_subdesborda_a_cero_se_rechaza() -> None:
    assert np.exp(-1000.0) == 0.0
    with pytest.raises(ValueError, match="estrictamente positivos"):
        laplaciano_3d(VOLUMEN_DOS_VOXELES, beta=1000.0)


@pytest.mark.parametrize("beta", [float("nan"), float("inf"), -1.0], ids=["nan", "inf", "negativo"])
def test_r1_t09_beta_invalido_se_rechaza(beta: float) -> None:
    with pytest.raises(ValueError, match="beta"):
        laplaciano_3d(VOLUMEN_DOS_VOXELES, beta=beta)


@pytest.mark.parametrize("valor", [float("nan"), float("inf")], ids=["nan", "inf"])
def test_r1_t09_intensidad_no_finita_se_rechaza(valor: float) -> None:
    volumen = np.array([[[0.0, valor]]], dtype=np.float32)
    with pytest.raises(ValueError, match="intensidades"):
        laplaciano_3d(volumen, beta=1.0)
