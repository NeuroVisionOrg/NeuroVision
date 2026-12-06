"""Pruebas del lector NIfTI 3D con volúmenes sintéticos creados en memoria."""

from gzip import compress
from hashlib import sha256

import nibabel as nib
import numpy as np
import pytest

from capa_3_traduccion.api_publica import leer_datos, previsualizar
from capa_3_traduccion.lectura_3d import leer_nifti_3d
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.geometria import InputMode


@pytest.fixture
def imagen_nifti() -> nib.Nifti1Image:
    """Crea 60 vóxeles con brillos conocidos, dos ejes cambiados y escala explícita."""
    valores = np.arange(60, dtype=np.int16).reshape((3, 4, 5))
    afin = np.array(
        [
            [0, -2, 0, 10],
            [2, 0, 0, -7],
            [0, 0, 2, 11],
            [0, 0, 0, 1],
        ],
        dtype=np.float64,
    )
    imagen = nib.Nifti1Image(valores, afin)
    imagen.header.set_xyzt_units("mm")
    imagen.header.set_slope_inter(2.0, 10.0)
    return imagen


@pytest.fixture
def limites() -> DataReadLimits:
    """Admite el volumen de prueba y deja espacio para los valores decodificados."""
    return DataReadLimits(
        max_axis_length=5,
        max_domain_elements=60,
        max_decompressed_bytes=4096,
    )


@pytest.mark.parametrize("comprimido", [False, True], ids=["nii", "nii-gz"])
def test_lector_conserva_intensidades_y_posicion_fisica(
    imagen_nifti: nib.Nifti1Image,
    limites: DataReadLimits,
    comprimido: bool,
) -> None:
    """Comprueba los 60 brillos y la ubicación física de un vóxel de referencia."""
    contenido = imagen_nifti.to_bytes()
    entrada = compress(contenido) if comprimido else contenido

    resultado = leer_nifti_3d(entrada, limits=limites, atol_mm=1e-5)

    # Calculamos el resultado esperado independientemente del lector.
    originales = np.arange(60, dtype=np.int16).reshape((3, 4, 5))
    esperados = originales.transpose(1, 0, 2)[::-1] * 2.0 + 10.0

    assert resultado.geometry.original_shape == (3, 4, 5)
    assert resultado.geometry.work_shape == (4, 3, 5)
    assert resultado.source_digest == sha256(entrada).hexdigest()
    np.testing.assert_array_equal(resultado.intensities, esperados)

    espacial = resultado.geometry.spatial
    assert espacial is not None
    assert espacial.spacing_mm == (2.0, 2.0, 2.0)

    indice_trabajo = np.array([1, 1, 3, 1])
    np.testing.assert_array_equal(
        espacial.t_work_to_original @ indice_trabajo,
        [1, 2, 3, 1],
    )
    np.testing.assert_allclose(
        espacial.h_work @ indice_trabajo,
        [6.0, -5.0, 17.0, 1.0],
    )
    assert resultado.intensities[1, 1, 3] == 76.0


@pytest.mark.parametrize("comprimido", [False, True], ids=["nii", "nii-gz"])
def test_rechaza_volumen_al_que_le_falta_un_voxel(
    imagen_nifti: nib.Nifti1Image,
    limites: DataReadLimits,
    comprimido: bool,
) -> None:
    """Detecta un volumen incompleto incluso si el contenedor gzip es válido."""
    # Cada vóxel int16 ocupa dos bytes. La cabecera sigue anunciando 60.
    incompleto = imagen_nifti.to_bytes()[:-2]
    entrada = compress(incompleto) if comprimido else incompleto

    with pytest.raises(DataReadError) as error:
        leer_nifti_3d(entrada, limits=limites, atol_mm=1e-5)

    assert error.value.code == DataReadCode.INVALID_IMAGE


def test_rechaza_volumen_que_supera_el_limite_de_voxeles(
    imagen_nifti: nib.Nifti1Image,
) -> None:
    """Rechaza los 60 vóxeles cuando el presupuesto admite como máximo 59."""
    limites = DataReadLimits(
        max_axis_length=5,
        max_domain_elements=59,
        max_decompressed_bytes=4096,
    )

    with pytest.raises(DataReadError) as error:
        leer_nifti_3d(imagen_nifti.to_bytes(), limits=limites, atol_mm=1e-5)

    assert error.value.code == DataReadCode.DECOMPRESSED_LIMIT


def test_rechaza_unidad_espacial_desconocida(
    imagen_nifti: nib.Nifti1Image,
    limites: DataReadLimits,
) -> None:
    """Impide interpretar las posiciones como milímetros si falta esa unidad."""
    imagen_nifti.header.set_xyzt_units("unknown")

    with pytest.raises(DataReadError) as error:
        leer_nifti_3d(imagen_nifti.to_bytes(), limits=limites, atol_mm=1e-5)

    assert error.value.code == DataReadCode.UNSUPPORTED_GEOMETRY


def test_rechaza_dos_afines_que_ubican_el_volumen_en_lugares_distintos(
    imagen_nifti: nib.Nifti1Image,
    limites: DataReadLimits,
) -> None:
    """Rechaza un desacuerdo de 10 mm entre las dos geometrías del encabezado."""
    afin_original = imagen_nifti.get_sform()
    afin_desplazada = afin_original.copy()
    afin_desplazada[0, 3] += 10.0

    # sform y qform son dos maneras de declarar la ubicación del mismo volumen.
    imagen_nifti.set_sform(afin_original, code=1)
    imagen_nifti.set_qform(afin_desplazada, code=1)

    with pytest.raises(DataReadError) as error:
        leer_nifti_3d(imagen_nifti.to_bytes(), limits=limites, atol_mm=1e-5)

    assert error.value.code == DataReadCode.UNSUPPORTED_GEOMETRY


def test_vista_axial_ubica_el_voxel_en_la_fila_y_columna_correctas(
    imagen_nifti: nib.Nifti1Image,
    limites: DataReadLimits,
) -> None:
    """Comprueba el brillo y la posición en pantalla de un corte del volumen."""
    datos = leer_datos(imagen_nifti.to_bytes(), InputMode.THREE_D, limits=limites)
    vista = previsualizar(datos)

    # La vista abarca todo el volumen. El contraste usa sus extremos globales.
    assert vista.uint8_view.shape == (4, 3, 5)
    assert (vista.display_min, vista.display_max) == (10.0, 128.0)

    # En pantalla, j es la fila e i es la columna. Elegimos el corte de índice 3.
    corte = vista.uint8_view[:, :, 3].T

    esperado = np.array(
        [
            [78, 56, 35, 13],
            [164, 143, 121, 99],
            [251, 229, 207, 186],
        ],
        dtype=np.uint8,
    )
    np.testing.assert_array_equal(corte, esperado)

    # El dato que usará el cálculo conserva su intensidad original decodificada.
    assert datos.intensities[1, 1, 3] == 76.0
