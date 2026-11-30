from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from scipy.sparse import csr_array

from capa_3_traduccion import sistema_2d
from capa_3_traduccion.imagenes import cargar_imagen_gris
from contratos.fallos_segmentacion import SystemBuildCode, SystemBuildError


def test_construye_sistema_ponderado_de_cuatro_pixeles() -> None:
    imagen = np.array([[0.8, 0.8], [0.8, 0.2]], dtype=np.float64)
    semillas = {(0, 0): 0, (0, 1): 1}

    sistema = sistema_2d.construir_sistema_2d(imagen, semillas, beta=2.0)

    matriz_esperada = [
        [1.48675226, -0.48675226],
        [-0.48675226, 0.97350451],
    ]
    vector_esperado = [0.0, 0.48675226]

    np.testing.assert_allclose(sistema.A.toarray(), matriz_esperada, atol=1e-8)
    np.testing.assert_allclose(sistema.b, vector_esperado, atol=1e-8)


def test_construye_sistema_de_cuatro_pixeles_del_mismo_brillo() -> None:
    imagen = np.full((2, 2), 0.8, dtype=np.float64)
    semillas = {(0, 0): 0, (0, 1): 1}

    sistema = sistema_2d.construir_sistema_2d(imagen, semillas, beta=2.0)

    np.testing.assert_array_equal(sistema.A.toarray(), [[2, -1], [-1, 2]])
    np.testing.assert_array_equal(sistema.b, [0, 1])


def test_rechaza_semillas_sin_zona_de_interes() -> None:
    imagen = np.full((2, 2), 0.8, dtype=np.float64)
    semillas = {(0, 0): 0}

    with pytest.raises(ValueError, match="zona de interés"):
        sistema_2d.construir_sistema_2d(imagen, semillas, beta=2.0)


def test_rechaza_semillas_sin_fondo() -> None:
    imagen = np.full((2, 2), 0.8, dtype=np.float64)
    semillas = {(0, 0): 1}

    with pytest.raises(ValueError, match="fondo"):
        sistema_2d.construir_sistema_2d(imagen, semillas, beta=2.0)


def test_rechaza_semilla_fuera_de_la_imagen() -> None:
    imagen = np.full((2, 2), 0.8, dtype=np.float64)
    semillas = {(0, 0): 0, (2, 0): 1}

    with pytest.raises(ValueError, match="fuera"):
        sistema_2d.construir_sistema_2d(imagen, semillas, beta=2.0)


def test_construye_sistema_desde_un_png(tmp_path: Path) -> None:
    ruta = tmp_path / "gris.png"
    Image.new("L", (2, 2), color=128).save(ruta)

    datos = cargar_imagen_gris(ruta)
    semillas = {(0, 0): 0, (0, 1): 1}
    sistema = sistema_2d.construir_sistema_2d(datos.pixels, semillas, beta=2.0)

    np.testing.assert_array_equal(sistema.A.toarray(), [[2, -1], [-1, 2]])
    np.testing.assert_array_equal(sistema.b, [0, 1])


def test_reconstruye_probabilidades_de_cuatro_pixeles() -> None:
    semillas = {(0, 0): 0, (0, 1): 1}
    fila_de = sistema_2d.indexar_incognitas_2d(2, 2, semillas)
    x = np.array([1 / 3, 2 / 3], dtype=np.float64)

    resultado = sistema_2d.reconstruir_probabilidades_2d((2, 2), semillas, fila_de, x)

    esperado = [[0.0, 1.0], [1 / 3, 2 / 3]]
    np.testing.assert_allclose(resultado, esperado)
    np.testing.assert_array_equal(sistema_2d.crear_mascara_2d(resultado, 0.5), [[0, 1], [0, 1]])


def test_mascara_incluye_pixeles_desde_el_umbral() -> None:
    probabilidades = np.array([[0.0, 1.0], [1 / 3, 0.5]], dtype=np.float64)

    mascara = sistema_2d.crear_mascara_2d(probabilidades, umbral=0.5)

    esperada = [[False, True], [False, True]]
    np.testing.assert_array_equal(mascara, esperada)


@pytest.mark.parametrize("brillos", [[0, 0, 1, 1], [0, 1, 1, 1]])
def test_rechaza_arista_de_peso_cero(brillos: list[int]) -> None:
    # La segunda variante pierde una arista entre dos semillas.
    with pytest.raises(SystemBuildError) as error:
        sistema_2d.construir_sistema_2d(
            np.array([brillos], dtype=float), {(0, 0): 0, (0, 1): 1}, 1000
        )
    assert error.value.code == SystemBuildCode.INVALID_WEIGHTS


def test_beta_cero_conserva_las_siete_aristas_del_recorte_2x3() -> None:
    imagen = np.array([[0, 1, 0], [1, 0, 1]], dtype=float)
    pares = list(sistema_2d.pares_vecinos_2d(2, 3))
    assert len(pares) == len(set(pares)) == 7

    for (f, c), (g, d) in pares:
        assert 0 <= f < 2 and 0 <= g < 2 and 0 <= c < 3 and 0 <= d < 3
        assert (g - f, d - c) in {(1, 0), (0, 1)}

    sistema = sistema_2d.construir_sistema_2d(imagen, {(0, 0): 0, (0, 2): 1}, 0)

    assert isinstance(sistema.A, csr_array)
    assert sistema.A.dtype == sistema.b.dtype == np.float64
    assert sistema.A.has_canonical_format
    assert sistema.A.nnz <= 5 * sistema.n
    assert np.all(sistema.A.data != 0)
    np.testing.assert_array_equal(
        sistema.A.toarray(), [[3, 0, -1, 0], [0, 2, -1, 0], [-1, -1, 3, -1], [0, 0, -1, 2]]
    )
    np.testing.assert_array_equal(sistema.b, [1, 0, 0, 1])


@pytest.mark.parametrize("beta", [-1, np.nan, np.inf, True, "2"])
def test_rechaza_beta_invalido(beta: object) -> None:
    with pytest.raises(ValueError, match="Beta"):
        sistema_2d.construir_sistema_2d(np.zeros((2, 2)), {(0, 0): 0, (0, 1): 1}, beta)


@pytest.mark.parametrize("valor", [-0.1, 1.1, np.nan, np.inf])
def test_rechaza_intensidad_invalida(valor: float) -> None:
    imagen = np.array([[0, 1], [0, valor]])
    with pytest.raises(ValueError):
        sistema_2d.construir_sistema_2d(imagen, {(0, 0): 0, (0, 1): 1}, 1)


@pytest.mark.parametrize("forma", [(4,), (0, 2), (1, 2, 2)])
def test_rechaza_forma_invalida(forma: tuple[int, ...]) -> None:
    with pytest.raises(ValueError):
        sistema_2d.construir_sistema_2d(np.zeros(forma), {(0, 0): 0, (0, 1): 1}, 1)


@pytest.mark.parametrize("etiqueta", [2, True, 1.0])
def test_rechaza_etiqueta_adicional_invalida(etiqueta: object) -> None:
    semillas = {(0, 0): 0, (0, 1): 1, (1, 0): etiqueta}
    with pytest.raises(ValueError, match="etiquetas"):
        sistema_2d.construir_sistema_2d(np.zeros((2, 2)), semillas, 1)


@pytest.mark.parametrize("posicion", [(1.0, 0), (True, 0), (-1, 0)])
def test_rechaza_posicion_de_semilla_invalida(posicion: tuple) -> None:
    with pytest.raises(ValueError):
        sistema_2d.construir_sistema_2d(np.zeros((2, 2)), {(0, 0): 0, posicion: 1}, 1)


def test_rechaza_region_sin_incognitas() -> None:
    with pytest.raises(ValueError, match="incógnita"):
        sistema_2d.construir_sistema_2d(np.zeros((1, 2)), {(0, 0): 0, (0, 1): 1}, 1)


@pytest.mark.parametrize("valor", [-0.1, 1.1, np.nan, np.inf])
def test_rechaza_probabilidad_invalida(valor: float) -> None:
    x = np.array([0.5, valor])
    with pytest.raises(ValueError):
        sistema_2d.reconstruir_probabilidades_2d(
            (2, 2), {(0, 0): 0, (0, 1): 1}, {(1, 0): 0, (1, 1): 1}, x
        )
    with pytest.raises(ValueError):
        sistema_2d.crear_mascara_2d(x.reshape(1, 2), 0.5)


@pytest.mark.parametrize("x", [np.array([0.5]), np.zeros((2, 1)), np.zeros(2, dtype=np.float32)])
def test_rechaza_vector_incompatible(x: np.ndarray) -> None:
    with pytest.raises(ValueError):
        sistema_2d.reconstruir_probabilidades_2d(
            (2, 2), {(0, 0): 0, (0, 1): 1}, {(1, 0): 0, (1, 1): 1}, x
        )


@pytest.mark.parametrize(
    "filas",
    [
        {(1, 0): 0},
        {(1, 0): 0, (1, 1): 0},
        {(0, 0): 0, (1, 1): 1},
        {(2, 0): 0, (1, 1): 1},
        {(1, 0): -1, (1, 1): 1},
        {(1, 0): 0, (1, 1): True},
    ],
)
def test_rechaza_correspondencia_invalida(filas: dict) -> None:
    with pytest.raises(ValueError):
        sistema_2d.reconstruir_probabilidades_2d(
            (2, 2), {(0, 0): 0, (0, 1): 1}, filas, np.zeros(len(filas))
        )


@pytest.mark.parametrize("umbral", [0, 1, -0.1, 1.1, np.nan, np.inf])
def test_rechaza_umbral_invalido(umbral: float) -> None:
    with pytest.raises(ValueError, match="umbral"):
        sistema_2d.crear_mascara_2d(np.array([[0.5]]), umbral)


@pytest.mark.parametrize(
    ("brillos", "semillas"),
    [
        ([0, 0, 1, 1], {(0, 0): 0, (0, 1): 1}),
        ([0, 0, 1, 1, 0], {(0, 0): 0, (0, 1): 1}),
        ([0, 0, 1, 1, 0, 0, 0], {(0, 0): 0, (0, 1): 1, (0, 4): 0}),
    ],
)
def test_rechaza_sistema_representado_invalido(brillos, semillas) -> None:
    with pytest.raises(SystemBuildError) as error:
        sistema_2d.construir_sistema_2d(np.array([brillos], dtype=float), semillas, 40)

    assert error.value.code == SystemBuildCode.INVALID_SYSTEM


def test_testigo_negativo_del_caso_indefinido() -> None:
    # Para z=(1,1,1), z^T A z es la suma de todos los coeficientes.
    w = float(np.exp(-40.0))
    filas = [[1, -1, 0], [-1, 1, -w], [0, -w, w]]

    assert sum(Fraction(v) for fila in filas for v in fila) == -Fraction(w)


def test_contraste_con_beta_cero_conserva_el_anclaje() -> None:
    imagen = np.array([[0, 0, 1, 1]], dtype=float)
    sistema = sistema_2d.construir_sistema_2d(imagen, {(0, 0): 0, (0, 1): 1}, 0)

    np.testing.assert_array_equal(sistema.A.toarray(), [[2, -1], [-1, 1]])
    np.testing.assert_array_equal(sistema.b, [1, 0])


def test_acepta_sistemas_ordinarios_con_redondeo() -> None:
    rng = np.random.default_rng(71029)
    con_margen_negativo = 0

    for alto, ancho in [(1, 3), (1, 5), (2, 2), (2, 3), (3, 2), (3, 4), (4, 3)]:
        for beta in (0, 0.5, 2, 8):
            for _ in range(8):
                imagen = rng.integers(256, size=(alto, ancho)).astype(float) / 255
                i, j = rng.choice(imagen.size, size=2, replace=False)
                semillas = {divmod(int(i), ancho): 0, divmod(int(j), ancho): 1}

                sistema = sistema_2d.construir_sistema_2d(imagen, semillas, beta)
                filas = sistema.A.toarray()  # Solo para estas matrices diminutas.
                assert np.linalg.cholesky(filas).shape == filas.shape

                if any(sum(Fraction(float(v)) for v in fila) < 0 for fila in filas):
                    con_margen_negativo += 1

    assert con_margen_negativo > 0
