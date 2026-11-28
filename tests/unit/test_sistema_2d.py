from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from capa_3_traduccion import sistema_2d
from capa_3_traduccion.api_publica import cargar_imagen_gris


def test_construye_sistema_ponderado_de_cuatro_pixeles() -> None:
    # Entrada: intensidades de la región y etiquetas de las dos semillas.
    imagen = np.array([[0.8, 0.8], [0.8, 0.2]], dtype=np.float64)
    semillas = {(0, 0): 0, (0, 1): 1}

    sistema = sistema_2d.construir_sistema_2d(imagen, semillas, beta=2.0)

    # Resultado esperado: primero la ecuación de C y después la de D.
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


def test_mascara_incluye_pixeles_desde_el_umbral() -> None:
    probabilidades = np.array([[0.0, 1.0], [1 / 3, 0.5]], dtype=np.float64)

    mascara = sistema_2d.crear_mascara_2d(probabilidades, umbral=0.5)

    esperada = [[False, True], [False, True]]
    np.testing.assert_array_equal(mascara, esperada)
