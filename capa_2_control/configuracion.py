"""Configuracion explicita del piloto sintetico; no son limites de produccion."""

from dataclasses import asdict, replace

from capa_2_control.recursos import ResourceLimits, ResourceLimits2D

_MIB = 1024**2


def validar_coherencia_perfil_piloto(limits: ResourceLimits) -> None:
    """Comprueba objetivos del piloto, no requisitos universales de ResourceLimits.

    Reserva espacio para dos archivos y JSON, o un arreglo en Base64 con
    metadatos. No garantiza que todos los payloads simultaneos quepan.
    La cota float64 cubre un arreglo de intensidades, no la memoria total.
    """
    if limits.max_request_bytes <= 2 * limits.max_file_bytes + limits.max_json_bytes:
        raise ValueError("max_request_bytes debe reservar margen para multipart")
    base64_bytes = 4 * ((limits.max_array_bytes + 2) // 3)
    if limits.max_response_bytes <= base64_bytes:
        raise ValueError("max_response_bytes debe reservar margen para metadatos")
    if limits.max_domain_elements > limits.max_axis_length**3:
        raise ValueError("max_domain_elements es incompatible con max_axis_length")
    if limits.max_decompressed_bytes < 8 * limits.max_domain_elements:
        raise ValueError("max_decompressed_bytes no cubre un dominio float64")
    if limits.max_array_bytes < limits.max_domain_elements:
        raise ValueError("max_array_bytes no cubre una vista uint8 del dominio")
    if limits.max_roi_elements > limits.max_domain_elements:
        raise ValueError("max_roi_elements supera max_domain_elements")
    min_seed_classes = 2
    if not min_seed_classes <= limits.max_seeds < limits.max_roi_elements:
        raise ValueError("max_seeds debe admitir ambas clases y dejar incognitas")
    if not (
        limits.max_roi_elements - limits.max_seeds
        <= limits.max_unknowns
        <= limits.max_roi_elements - 2
    ):
        raise ValueError("max_unknowns es incompatible con ROI y semillas del piloto")


def limites_piloto_sintetico() -> ResourceLimits:
    """Perfil optativo para ensayos sinteticos 2D/3D; pendiente de mediciones.

    No activa rutas ni elige beta, omega o tolerancias del solver. La
    concurrencia corresponde a una instancia de aplicacion, no a un cluster.
    """
    limits = ResourceLimits(
        max_request_bytes=5 * _MIB,
        max_file_bytes=_MIB,
        max_json_bytes=2 * _MIB,
        max_decompressed_bytes=4 * _MIB,
        max_axis_length=128,
        max_domain_elements=32_768,
        max_roi_elements=4096,
        max_unknowns=4094,
        max_seeds=2048,
        max_iterations=2000,
        max_array_bytes=2 * _MIB,
        max_response_bytes=4 * _MIB,
        max_concurrent_requests=1,
    )
    validar_coherencia_perfil_piloto(limits)
    return limits


def limites_perfil_real_2d() -> ResourceLimits2D:
    """Perfil optativo evaluado con dominios sinteticos de 512 por 512."""
    base = limites_piloto_sintetico()
    expanded = replace(
        base,
        max_axis_length=512,
        max_domain_elements=262_144,
    )
    validar_coherencia_perfil_piloto(expanded)

    if expanded.max_domain_elements > expanded.max_axis_length**2:
        raise ValueError("dominio 2D incompatible con longitud de eje")

    return ResourceLimits2D(
        **asdict(base),
        max_axis_length_2d=expanded.max_axis_length,
        max_domain_elements_2d=expanded.max_domain_elements,
    )


def limites_perfil_demostracion() -> ResourceLimits2D:
    """Perfil optativo 2D/3D con ROI ampliada para demostraciones locales."""
    limits = replace(
        limites_perfil_real_2d(),
        max_roi_elements=16_384,
        max_unknowns=16_382,
    )
    validar_coherencia_perfil_piloto(limits)
    return limits
