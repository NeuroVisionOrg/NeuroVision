"""PL05.2c.3a: perfil piloto explicito y objetivos de coherencia."""

from dataclasses import asdict, replace

import pytest

from capa_2_control.configuracion import (
    limites_perfil_demostracion,
    limites_perfil_real_2d,
    limites_piloto_sintetico,
    validar_coherencia_perfil_piloto,
)
from capa_2_control.recursos import ResourceCode, ResourceLimitError
from contratos.geometria import InputMode

_MIB = 1024**2


def test_perfil_piloto_tiene_los_trece_presupuestos_explicitos() -> None:
    assert asdict(limites_piloto_sintetico()) == {
        "max_request_bytes": 5 * _MIB,
        "max_file_bytes": _MIB,
        "max_json_bytes": 2 * _MIB,
        "max_decompressed_bytes": 4 * _MIB,
        "max_axis_length": 128,
        "max_domain_elements": 32_768,
        "max_roi_elements": 4096,
        "max_unknowns": 4094,
        "max_seeds": 2048,
        "max_iterations": 2000,
        "max_array_bytes": 2 * _MIB,
        "max_response_bytes": 4 * _MIB,
        "max_concurrent_requests": 1,
    }


@pytest.mark.parametrize(
    "field,value,message",
    [
        ("max_request_bytes", 4 * _MIB, "multipart"),
        ("max_response_bytes", 2_796_204, "metadatos"),
        ("max_axis_length", 31, "max_axis_length"),
        ("max_decompressed_bytes", 262_143, "float64"),
        ("max_array_bytes", 32_767, "uint8"),
        ("max_roi_elements", 32_769, "max_domain_elements"),
        ("max_seeds", 1, "max_seeds"),
        ("max_seeds", 4096, "max_seeds"),
        ("max_unknowns", 2047, "max_unknowns"),
        ("max_unknowns", 4095, "max_unknowns"),
    ],
)
def test_incoherencia_se_rechaza_en_el_perfil_no_en_resource_limits(
    field: str, value: int, message: str
) -> None:
    limits = replace(limites_piloto_sintetico(), **{field: value})
    with pytest.raises(ValueError, match=message):
        validar_coherencia_perfil_piloto(limits)


def test_coherencia_no_exige_utilizar_el_maximo_de_incognitas() -> None:
    limits = replace(limites_piloto_sintetico(), max_unknowns=2048)
    validar_coherencia_perfil_piloto(limits)
    limits.validar_roi(4096, 2048)
    with pytest.raises(ResourceLimitError) as error:
        limits.validar_roi(4096, 2047)
    assert error.value.code == ResourceCode.ROI_LIMIT


def test_perfil_reserva_margen_para_dos_archivos_y_un_json() -> None:
    limits = limites_piloto_sintetico()
    payload = 2 * limits.max_file_bytes + limits.max_json_bytes
    assert limits.max_request_bytes - payload == _MIB
    limits.validar_cuerpo(payload + _MIB)
    with pytest.raises(ResourceLimitError) as error:
        limits.validar_cuerpo(payload + _MIB + 1)
    assert error.value.code == ResourceCode.PAYLOAD_LIMIT


def test_perfil_reserva_margen_para_un_arreglo_base64() -> None:
    limits = limites_piloto_sintetico()
    base64_bytes = 4 * ((limits.max_array_bytes + 2) // 3)
    assert base64_bytes == 2_796_204
    assert limits.max_response_bytes - base64_bytes == 1_398_100
    limits.validar_arreglo(limits.max_array_bytes)
    limits.validar_respuesta(base64_bytes)


def test_perfil_real_2d_conserva_presupuestos_comunes() -> None:
    base = limites_piloto_sintetico()
    profile = limites_perfil_real_2d()

    assert {key: getattr(profile, key) for key in asdict(base)} == asdict(base)

    assert profile.limites_lectura(InputMode.THREE_D) == base.limites_lectura(InputMode.THREE_D)

    read = profile.limites_lectura(InputMode.TWO_D)
    assert read.max_axis_length == 512
    assert read.max_domain_elements == 262_144
    assert read.max_decompressed_bytes == base.max_decompressed_bytes


@pytest.mark.parametrize(
    "shape",
    [(512, 512), (128, 2, 2), (32, 32, 32)],
)
def test_perfil_real_admite_formas_validas(shape: tuple[int, ...]) -> None:
    limites_perfil_real_2d().validar_forma(shape)


@pytest.mark.parametrize(
    "shape",
    [(513, 1), (1, 513), (129, 2, 2), (33, 32, 32)],
)
def test_perfil_real_conserva_fronteras(shape: tuple[int, ...]) -> None:
    with pytest.raises(ResourceLimitError) as error:
        limites_perfil_real_2d().validar_forma(shape)

    assert error.value.code == ResourceCode.DECOMPRESSED_LIMIT


def test_perfil_real_conserva_limite_roi() -> None:
    profile = limites_perfil_real_2d()
    profile.validar_roi(4096, 2)

    with pytest.raises(ResourceLimitError) as error:
        profile.validar_roi(4097, 2)

    assert error.value.code == ResourceCode.ROI_LIMIT


@pytest.mark.parametrize(
    "field",
    ["max_axis_length_2d", "max_domain_elements_2d"],
)
@pytest.mark.parametrize("value", [0, -1, True])
def test_perfil_real_rechaza_limites_invalidos(
    field: str,
    value: object,
) -> None:
    with pytest.raises(ValueError, match=field):
        replace(limites_perfil_real_2d(), **{field: value})


def test_perfil_demostracion_amplia_exclusivamente_roi_e_incognitas() -> None:
    previous = limites_perfil_real_2d()
    profile = limites_perfil_demostracion()

    assert profile == replace(previous, max_roi_elements=16_384, max_unknowns=16_382)
    profile.validar_roi(16_384, 2)
    profile.validar_roi(16_384, 2048)

    for elements, seeds in ((16_385, 2), (16_384, 2049)):
        with pytest.raises(ResourceLimitError) as error:
            profile.validar_roi(elements, seeds)
        assert error.value.code == ResourceCode.ROI_LIMIT

    previous.validar_roi(4096, 2)
    with pytest.raises(ResourceLimitError) as error:
        previous.validar_roi(4097, 2)
    assert error.value.code == ResourceCode.ROI_LIMIT
