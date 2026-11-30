"""Repite los escenarios HTTP v2 existentes con el perfil explicito de Control."""

from capa_2_control.configuracion import limites_piloto_sintetico
from tests.integration.test_fixtures_resultados_http_v2 import generar_ejemplos


def test_perfil_piloto_conserva_los_26_ejemplos_http() -> None:
    baseline = generar_ejemplos()
    pilot = generar_ejemplos(limits=limites_piloto_sintetico())
    assert len(pilot["examples"]) == 26
    # Mismos estados, codigos, identidades, DTO y bytes binarios con dobles.
    assert pilot == baseline
