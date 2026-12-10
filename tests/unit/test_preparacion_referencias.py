"""Pruebas de preparacion de referencias para evaluacion."""

from gzip import compress
from hashlib import sha256
from io import BytesIO

import nibabel as nib
import numpy as np
import pytest
from PIL import Image

from capa_3_traduccion.api_publica import preparar_referencia
from capa_3_traduccion.lectura_3d import leer_nifti_3d
from capa_3_traduccion.referencias import _preparar_referencia_2d, _preparar_referencia_3d
from contratos.admision import DataReadCode, DataReadError, DataReadLimits
from contratos.datos import AlignedReference, ReferencePolicy
from contratos.fallos_segmentacion import InvalidReferenceError
from contratos.geometria import InputGeometry, InputMode
from contratos.imagen import ROISelection
from contratos.volumen import ROI3DSelection


@pytest.fixture
def limites():
    """Presupuesto de lectura para las pruebas sinteticas."""
    return DataReadLimits(
        max_decompressed_bytes=4096,
        max_axis_length=64,
        max_domain_elements=4096,
    )


def crear_png(pixeles):
    """Convierte una matriz de prueba en un PNG en memoria."""
    with BytesIO() as salida:
        Image.fromarray(pixeles).save(salida, format="PNG")
        return salida.getvalue()


def geometria_2d(alto=4, ancho=4):
    """Representa la geometria de la imagen original."""
    return InputGeometry(
        mode=InputMode.TWO_D,
        original_shape=(alto, ancho),
        work_shape=(alto, ancho),
        source_format="JPEG",
    )


def test_referencia_2d_umbral_brisc(limites):
    """Comprueba el umbral exacto de la politica BRISC."""
    pixeles = np.array(
        [
            [0, 10, 127, 128],
            [129, 246, 250, 255],
            [0, 127, 128, 255],
            [255, 128, 127, 0],
        ],
        dtype=np.uint8,
    )

    contenido = crear_png(pixeles)
    geometria = geometria_2d()
    roi = ROISelection(0, 0, 4, 4)

    resultado = _preparar_referencia_2d(contenido, geometria, roi, limits=limites)

    esperado = np.array(
        [
            [False, False, False, True],
            [True, True, True, True],
            [False, False, True, True],
            [True, True, False, False],
        ],
        dtype=bool,
    )

    assert isinstance(resultado, AlignedReference)
    assert resultado.reference_policy == ReferencePolicy.BRISC_BIN_128
    assert resultado.reference_id == sha256(contenido).hexdigest()
    assert resultado.geometry is geometria
    assert resultado.roi == roi
    assert resultado.mask.dtype == np.dtype("bool")

    np.testing.assert_array_equal(resultado.mask, esperado)


def test_referencia_2d_recorte_roi(limites):
    """Comprueba las coordenadas y el recorte exacto de la ROI."""
    pixeles = np.array(
        [
            [255, 0, 0, 255],
            [0, 128, 127, 255],
            [255, 0, 255, 0],
            [0, 255, 128, 0],
        ],
        dtype=np.uint8,
    )

    roi = ROISelection(1, 0, 3, 3)

    resultado = _preparar_referencia_2d(
        crear_png(pixeles),
        geometria_2d(),
        roi,
        limits=limites,
    )

    esperado = np.array(
        [
            [False, False],
            [True, False],
            [False, True],
        ],
        dtype=bool,
    )

    np.testing.assert_array_equal(resultado.mask, esperado)


def test_referencia_2d_dimensiones_incompatibles(limites):
    """Rechaza referencias con dimensiones diferentes al original."""
    contenido = crear_png(np.zeros((5, 4), dtype=np.uint8))

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_2d(
            contenido,
            geometria_2d(),
            ROISelection(0, 0, 4, 4),
            limits=limites,
        )


def test_referencia_2d_roi_fuera_del_dominio(limites):
    """Rechaza una ROI que excede la imagen original."""
    contenido = crear_png(np.zeros((4, 4), dtype=np.uint8))

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_2d(
            contenido,
            geometria_2d(),
            ROISelection(0, 0, 5, 4),
            limits=limites,
        )


@pytest.mark.parametrize(
    "contenido",
    [b"", b"archivo invalido", b"\x89PNG\r\n\x1a\n"],
)
def test_referencia_2d_archivo_invalido(contenido, limites):
    """Rechaza archivos vacios, desconocidos o truncados."""
    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_2d(
            contenido,
            geometria_2d(),
            ROISelection(0, 0, 4, 4),
            limits=limites,
        )


def test_referencia_2d_rechaza_color(limites):
    """Rechaza una referencia RGB con canales diferentes."""
    pixeles = np.zeros((4, 4, 3), dtype=np.uint8)
    pixeles[:, :, 0] = 255

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_2d(
            crear_png(pixeles),
            geometria_2d(),
            ROISelection(0, 0, 4, 4),
            limits=limites,
        )


def test_referencia_2d_limite_recursos():
    """Conserva el codigo de error de presupuesto excedido."""
    limites = DataReadLimits(
        max_decompressed_bytes=16,
        max_axis_length=64,
        max_domain_elements=4096,
    )

    contenido = crear_png(np.zeros((4, 4), dtype=np.uint8))

    with pytest.raises(DataReadError) as error:
        _preparar_referencia_2d(
            contenido,
            geometria_2d(),
            ROISelection(0, 0, 4, 4),
            limits=limites,
        )

    assert error.value.code == DataReadCode.DECOMPRESSED_LIMIT


def crear_nifti(voxeles, afin=None):
    """Genera un volumen NIfTI sintetico con geometria declarada."""
    if afin is None:
        afin = np.eye(4, dtype=np.float64)

    imagen = nib.Nifti1Image(voxeles, afin)
    imagen.header.set_xyzt_units("mm")
    imagen.set_sform(afin, code=1)
    imagen.set_qform(afin, code=0)
    imagen.header.set_slope_inter(1.0, 0.0)

    return imagen.to_bytes()


def geometria_3d(limites, shape=(4, 5, 6)):
    """Obtiene la geometria original usando el lector real."""
    contenido = crear_nifti(np.zeros(shape, dtype=np.int16))

    datos = leer_nifti_3d(
        contenido,
        limits=limites,
        atol_mm=1e-5,
    )

    return datos.geometry


@pytest.fixture
def etiquetas_3d():
    """Volumen con posiciones conocidas de fondo, edema y tumor."""
    etiquetas = np.zeros((4, 5, 6), dtype=np.int16)

    etiquetas[1, 2, 3] = 2
    etiquetas[2, 3, 4] = 2
    etiquetas[1, 3, 3] = 1
    etiquetas[0, 0, 0] = 2

    return etiquetas


def test_referencia_3d_etiquetas_y_roi(limites, etiquetas_3d):
    """Conserva solo el tumor activo dentro de la ROI."""
    geometria = geometria_3d(limites)
    contenido = crear_nifti(etiquetas_3d)
    roi = ROI3DSelection(1, 2, 3, 3, 4, 5)

    resultado = _preparar_referencia_3d(
        contenido,
        geometria,
        roi,
        limits=limites,
    )

    esperado = np.zeros((2, 2, 2), dtype=bool)
    esperado[0, 0, 0] = True
    esperado[1, 1, 1] = True

    assert isinstance(resultado, AlignedReference)
    assert resultado.geometry is geometria
    assert resultado.roi == roi
    assert resultado.reference_policy == ReferencePolicy.ITKSNAP_LABEL_2
    assert resultado.reference_id == sha256(contenido).hexdigest()
    assert resultado.mask.dtype == np.dtype("bool")

    np.testing.assert_array_equal(resultado.mask, esperado)


def test_referencia_3d_eje_invertido(limites, etiquetas_3d):
    """Acepta una inversion de eje que conserva la cuadricula fisica."""
    geometria = geometria_3d(limites)

    afin = np.eye(4, dtype=np.float64)
    afin[0, 0] = -1
    afin[0, 3] = etiquetas_3d.shape[0] - 1

    contenido = crear_nifti(
        etiquetas_3d[::-1, :, :],
        afin,
    )

    resultado = _preparar_referencia_3d(
        contenido,
        geometria,
        ROI3DSelection(0, 0, 0, 4, 5, 6),
        limits=limites,
    )

    esperado = np.zeros((4, 5, 6), dtype=bool)
    esperado[1, 2, 3] = True
    esperado[2, 3, 4] = True
    esperado[0, 0, 0] = True

    np.testing.assert_array_equal(resultado.mask, esperado)


def test_referencia_3d_ejes_permutados(limites, etiquetas_3d):
    """Acepta otro orden de almacenamiento sin remuestrear."""
    geometria = geometria_3d(limites)

    afin = np.array(
        [
            [0, 1, 0, 0],
            [1, 0, 0, 0],
            [0, 0, 1, 0],
            [0, 0, 0, 1],
        ],
        dtype=np.float64,
    )

    contenido = crear_nifti(
        etiquetas_3d.transpose(1, 0, 2),
        afin,
    )

    resultado = _preparar_referencia_3d(
        contenido,
        geometria,
        ROI3DSelection(0, 0, 0, 4, 5, 6),
        limits=limites,
    )

    esperado = np.zeros((4, 5, 6), dtype=bool)
    esperado[1, 2, 3] = True
    esperado[2, 3, 4] = True
    esperado[0, 0, 0] = True

    np.testing.assert_array_equal(resultado.mask, esperado)


def test_referencia_3d_comprimida(limites, etiquetas_3d):
    """Acepta referencias NIfTI comprimidas con gzip."""
    contenido = compress(crear_nifti(etiquetas_3d), mtime=0)

    resultado = _preparar_referencia_3d(
        contenido,
        geometria_3d(limites),
        ROI3DSelection(0, 0, 0, 4, 5, 6),
        limits=limites,
    )

    esperado = np.zeros((4, 5, 6), dtype=bool)
    esperado[1, 2, 3] = True
    esperado[2, 3, 4] = True
    esperado[0, 0, 0] = True

    assert resultado.reference_id == sha256(contenido).hexdigest()
    np.testing.assert_array_equal(resultado.mask, esperado)


def test_referencia_3d_dimensiones_incompatibles(limites):
    """Rechaza un volumen con dimensiones diferentes."""
    contenido = crear_nifti(np.zeros((5, 5, 6), dtype=np.int16))

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_3d(
            contenido,
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            limits=limites,
        )


@pytest.mark.parametrize("desplazamiento", [0.01, 1.0, 10.0])
def test_referencia_3d_desplazamiento(limites, etiquetas_3d, desplazamiento):
    """Rechaza cuadriculas desplazadas fisicamente."""
    afin = np.eye(4, dtype=np.float64)
    afin[0, 3] = desplazamiento

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_3d(
            crear_nifti(etiquetas_3d, afin),
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            limits=limites,
        )


def test_referencia_3d_espaciado_incompatible(limites, etiquetas_3d):
    """Rechaza volumenes con un espaciado fisico diferente."""
    afin = np.diag([2.0, 2.0, 2.0, 1.0])

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_3d(
            crear_nifti(etiquetas_3d, afin),
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            limits=limites,
        )


@pytest.mark.parametrize("etiqueta", [-1, 3, 255, 1.5])
def test_referencia_3d_etiquetas_invalidas(limites, etiqueta):
    """Rechaza etiquetas desconocidas o fraccionarias."""
    etiquetas = np.zeros((4, 5, 6), dtype=np.float32)
    etiquetas[1, 2, 3] = etiqueta

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_3d(
            crear_nifti(etiquetas),
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            limits=limites,
        )


def test_referencia_3d_etiqueta_invalida_fuera_roi(limites, etiquetas_3d):
    """Valida las etiquetas de todo el dominio."""
    etiquetas_3d[0, 0, 0] = 3

    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_3d(
            crear_nifti(etiquetas_3d),
            geometria_3d(limites),
            ROI3DSelection(1, 2, 3, 3, 4, 5),
            limits=limites,
        )


def test_referencia_3d_roi_invalida(limites, etiquetas_3d):
    """Rechaza una ROI fuera del volumen."""
    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_3d(
            crear_nifti(etiquetas_3d),
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 5, 5, 6),
            limits=limites,
        )


@pytest.mark.parametrize("contenido", [b"", b"archivo invalido"])
def test_referencia_3d_archivo_invalido(limites, contenido):
    """Rechaza archivos que no contienen un NIfTI valido."""
    with pytest.raises(InvalidReferenceError):
        _preparar_referencia_3d(
            contenido,
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            limits=limites,
        )


def test_referencia_3d_limite_recursos(limites, etiquetas_3d):
    """Conserva el error de limite de descompresion."""
    limites_reducidos = DataReadLimits(
        max_decompressed_bytes=400,
        max_axis_length=64,
        max_domain_elements=4096,
    )

    with pytest.raises(DataReadError) as error:
        _preparar_referencia_3d(
            crear_nifti(etiquetas_3d),
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            limits=limites_reducidos,
        )

    assert error.value.code == DataReadCode.DECOMPRESSED_LIMIT


def test_api_publica_referencia_2d(limites):
    """Comprueba el acceso a la politica BRISC desde la API publica."""
    pixeles = np.full((4, 4), 255, dtype=np.uint8)

    resultado = preparar_referencia(
        crear_png(pixeles),
        geometria_2d(),
        ROISelection(0, 0, 4, 4),
        ReferencePolicy.BRISC_BIN_128,
        limits=limites,
    )

    assert isinstance(resultado, AlignedReference)
    assert resultado.mask.all()
    assert resultado.reference_policy == ReferencePolicy.BRISC_BIN_128


def test_api_publica_referencia_3d(limites, etiquetas_3d):
    """Comprueba el acceso a la politica ITKSNAP desde la API publica."""
    resultado = preparar_referencia(
        crear_nifti(etiquetas_3d),
        geometria_3d(limites),
        ROI3DSelection(0, 0, 0, 4, 5, 6),
        ReferencePolicy.ITKSNAP_LABEL_2,
        limits=limites,
    )

    esperado = np.zeros((4, 5, 6), dtype=bool)
    esperado[1, 2, 3] = True
    esperado[2, 3, 4] = True
    esperado[0, 0, 0] = True

    assert resultado.reference_policy == ReferencePolicy.ITKSNAP_LABEL_2
    np.testing.assert_array_equal(resultado.mask, esperado)


def test_api_rechaza_politica_3d_en_2d(limites):
    """Impide utilizar etiquetas ITKSNAP en imagenes 2D."""
    with pytest.raises(InvalidReferenceError):
        preparar_referencia(
            crear_png(np.zeros((4, 4), dtype=np.uint8)),
            geometria_2d(),
            ROISelection(0, 0, 4, 4),
            ReferencePolicy.ITKSNAP_LABEL_2,
            limits=limites,
        )


def test_api_rechaza_politica_2d_en_3d(limites, etiquetas_3d):
    """Impide utilizar la politica BRISC en volumenes 3D."""
    with pytest.raises(InvalidReferenceError):
        preparar_referencia(
            crear_nifti(etiquetas_3d),
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            ReferencePolicy.BRISC_BIN_128,
            limits=limites,
        )


def test_api_rechaza_roi_3d_en_2d(limites):
    """Rechaza una ROI volumetrica en una referencia 2D."""
    with pytest.raises(InvalidReferenceError):
        preparar_referencia(
            crear_png(np.zeros((4, 4), dtype=np.uint8)),
            geometria_2d(),
            ROI3DSelection(0, 0, 0, 4, 4, 4),
            ReferencePolicy.BRISC_BIN_128,
            limits=limites,
        )


def test_api_rechaza_roi_2d_en_3d(limites, etiquetas_3d):
    """Rechaza una ROI plana en una referencia 3D."""
    with pytest.raises(InvalidReferenceError):
        preparar_referencia(
            crear_nifti(etiquetas_3d),
            geometria_3d(limites),
            ROISelection(0, 0, 4, 4),
            ReferencePolicy.ITKSNAP_LABEL_2,
            limits=limites,
        )


def crear_nifti_escalado(voxeles, pendiente, desplazamiento):
    """Genera un NIfTI con una escala explicita en su cabecera."""
    afin = np.eye(4, dtype=np.float64)

    imagen = nib.Nifti1Image(voxeles, afin)
    imagen.header.set_xyzt_units("mm")
    imagen.set_sform(afin, code=1)
    imagen.set_qform(afin, code=0)
    imagen.header.set_slope_inter(pendiente, desplazamiento)

    return imagen.to_bytes()


def test_referencia_3d_escala_exacta(limites, etiquetas_3d):
    """Acepta una escala exacta que recupera las etiquetas permitidas."""
    contenido = crear_nifti_escalado(
        etiquetas_3d * 2,
        0.5,
        0.0,
    )

    resultado = preparar_referencia(
        contenido,
        geometria_3d(limites),
        ROI3DSelection(0, 0, 0, 4, 5, 6),
        ReferencePolicy.ITKSNAP_LABEL_2,
        limits=limites,
    )

    esperado = np.zeros((4, 5, 6), dtype=bool)
    esperado[1, 2, 3] = True
    esperado[2, 3, 4] = True
    esperado[0, 0, 0] = True

    np.testing.assert_array_equal(resultado.mask, esperado)


@pytest.mark.parametrize(
    ("pendiente", "desplazamiento"),
    [
        (0.5, 0.0),
        (2.0, 0.0),
        (1.0, 1.0),
    ],
)
def test_referencia_3d_rechaza_escala_incompatible(
    limites, etiquetas_3d, pendiente, desplazamiento
):
    """Rechaza escalas que producen etiquetas no permitidas."""
    contenido = crear_nifti_escalado(
        etiquetas_3d,
        pendiente,
        desplazamiento,
    )

    with pytest.raises(InvalidReferenceError):
        preparar_referencia(
            contenido,
            geometria_3d(limites),
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            ReferencePolicy.ITKSNAP_LABEL_2,
            limits=limites,
        )


def test_referencia_3d_discrepancia_acumulada_esquinas(limites, etiquetas_3d):
    """Rechaza diferencias geometricas acumuladas en las esquinas."""
    geometria = geometria_3d(limites)
    espacial = geometria.spatial

    assert espacial is not None

    tolerancia = espacial.atol_mm

    # Diferencia por voxel inferior a la tolerancia geometrica.
    diferencia = tolerancia / 2
    espaciado = 1.0 + diferencia

    afin = np.diag([espaciado, espaciado, espaciado, 1.0])

    contenido = crear_nifti(etiquetas_3d, afin)

    # Leer la referencia para comprobar su geometria real decodificada.
    referencia = leer_nifti_3d(
        contenido,
        limits=limites,
        atol_mm=tolerancia,
    )

    espacial_ref = referencia.geometry.spatial
    assert espacial_ref is not None

    # Las dimensiones deben ser compatibles.
    assert referencia.geometry.work_shape == geometria.work_shape

    # La comparacion directa de afines debe superar la validacion.
    assert np.allclose(
        espacial.h_work,
        espacial_ref.h_work,
        rtol=0,
        atol=tolerancia,
    )

    # La diferencia acumulada en la esquina debe superar la tolerancia.
    esquina = np.array(
        [eje - 1 for eje in geometria.work_shape] + [1],
        dtype=np.float64,
    )

    esquina_original = espacial.h_work @ esquina
    esquina_referencia = espacial_ref.h_work @ esquina

    assert not np.allclose(
        esquina_original,
        esquina_referencia,
        rtol=0,
        atol=tolerancia,
    )

    # La API publica debe rechazar la referencia por las esquinas.
    with pytest.raises(
        InvalidReferenceError,
        match="Las cuadriculas no coinciden en el espacio fisico",
    ):
        preparar_referencia(
            contenido,
            geometria,
            ROI3DSelection(0, 0, 0, 4, 5, 6),
            ReferencePolicy.ITKSNAP_LABEL_2,
            limits=limites,
        )
