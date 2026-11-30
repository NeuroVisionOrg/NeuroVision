"""PL05.2c.3a: perfil piloto explicito y objetivos de coherencia."""

from dataclasses import asdict, replace

import pytest

from capa_2_control.configuracion import (
    limites_piloto_sintetico,
    validar_coherencia_perfil_piloto,
)
from capa_2_control.recursos import ResourceCode, ResourceLimitError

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
