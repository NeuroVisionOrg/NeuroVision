"""Material FX-07: entradas adversas y expectativas, sin algoritmos productivos."""

from dataclasses import dataclass
from io import BytesIO

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from tests.apoyo.fixtures_aceptacion_2d import crear_fx01


@dataclass(frozen=True, slots=True)
class ArchivoFX07:
    filename: str
    content: bytes
    mode: str
    stage: str
    code: str
    http_status: int


def _imagen_bytes(image: Image.Image, image_format: str) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


def archivos_fx07_2d() -> tuple[ArchivoFX07, ...]:
    rgb = Image.new("RGB", (2, 2), (12, 40, 90))
    rgba = Image.new("RGBA", (2, 2), (20, 20, 20, 100))
    gif = _imagen_bytes(Image.new("L", (2, 2), 128), "GIF")
    jpeg = BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("L", (3, 2), 128).save(jpeg, format="JPEG", exif=exif)
    contrast = Image.fromarray(np.array([[0, 0, 255, 255]], dtype=np.uint8))
    return (
        ArchivoFX07(
            "FX-07-rgb.png", _imagen_bytes(rgb, "PNG"), "2d", "input", "UNSUPPORTED_COLOR", 422
        ),
        ArchivoFX07(
            "FX-07-rgba.png", _imagen_bytes(rgba, "PNG"), "2d", "input", "UNSUPPORTED_COLOR", 422
        ),
        ArchivoFX07("FX-07-falso.png", gif, "2d", "input", "UNSUPPORTED_FORMAT", 415),
        ArchivoFX07(
            "FX-07-truncado.png", crear_fx01().png()[:40], "2d", "input", "INVALID_IMAGE", 422
        ),
        ArchivoFX07("FX-07-exif.jpg", jpeg.getvalue(), "2d", "input", "UNSUPPORTED_GEOMETRY", 422),
        ArchivoFX07(
            "FX-07-subdesbordamiento.png",
            _imagen_bytes(contrast, "PNG"),
            "2d",
            "system",
            "INVALID_WEIGHTS",
            422,
        ),
    )


@dataclass(frozen=True, slots=True)
class SeleccionFX07:
    name: str
    fragment: dict[str, object]
    code: str


def selecciones_fx07() -> tuple[SeleccionFX07, ...]:
    """Fragmentos JSON deliberadamente invalidos; no son DTO ya validados."""
    bg = {"x": 0, "y": 0, "label": "background"}
    fg = {"x": 1, "y": 0, "label": "foreground"}
    base = {
        "mode": "2d",
        "work_shape": [2, 2],
        "roi": {"x_min": 0, "y_min": 0, "x_max": 2, "y_max": 2},
        "seeds": [bg, fg],
    }
    volume = {
        "mode": "3d",
        "work_shape": [4, 2, 2],
        "roi": {"i_min": 0, "j_min": 0, "k_min": 0, "i_max": 4, "j_max": 2, "k_max": 2},
        "seeds": [
            {"i": 0, "j": 0, "k": 0, "label": "background"},
            {"i": 1, "j": 0, "k": 2, "label": "foreground"},
        ],
    }
    cases = (
        SeleccionFX07("duplicate", {**base, "seeds": [bg, {**fg, "x": 0}]}, "DUPLICATE_SEEDS"),
        SeleccionFX07("missing_class", {**base, "seeds": [bg]}, "MISSING_SEED_CLASS"),
        SeleccionFX07(
            "empty_roi",
            {**base, "roi": {"x_min": 1, "y_min": 0, "x_max": 1, "y_max": 2}},
            "INVALID_ROI",
        ),
        SeleccionFX07("exclusive_x", {**base, "seeds": [bg, {**fg, "x": 2}]}, "SEED_OUT_OF_BOUNDS"),
        SeleccionFX07(
            "no_unknowns",
            {**base, "roi": {"x_min": 0, "y_min": 0, "x_max": 2, "y_max": 1}},
            "NO_UNKNOWNS",
        ),
        SeleccionFX07("exclusive_k", volume, "SEED_OUT_OF_BOUNDS"),
        SeleccionFX07(
            "roi_outside_volume",
            {
                **volume,
                "roi": {
                    "i_min": 0,
                    "j_min": 0,
                    "k_min": 0,
                    "i_max": 5,
                    "j_max": 2,
                    "k_max": 2,
                },
                "seeds": [
                    {"i": 0, "j": 0, "k": 0, "label": "background"},
                    {"i": 1, "j": 0, "k": 1, "label": "foreground"},
                ],
            },
            "INVALID_ROI",
        ),
    )
    return cases


def grafo_fx07() -> dict[str, object]:
    """Grafo explicitamente desconectado y contraejemplo de peso subdesbordado."""
    return {
        "disconnected": {
            "nodes": [0, 1, 2, 3],
            "edges": [[0, 1], [2, 3]],
            "seed_flat_indices": [0, 1],
            "seed_values": [0, 1],
            "unknown_flat_indices": [2, 3],
            "A_dense_oracle": [[1.0, -1.0], [-1.0, 1.0]],
            "b": [0.0, 0.0],
            "expected_code": "UNSEEDED_COMPONENT",
        },
        "underflow": {
            "filename": "FX-07-subdesbordamiento.png",
            "roi": {"x_min": 0, "y_min": 0, "x_max": 4, "y_max": 1},
            "seeds": [
                {"x": 0, "y": 0, "label": "background"},
                {"x": 1, "y": 0, "label": "foreground"},
            ],
            "normalized_roi": [[0.0, 0.0, 1.0, 1.0]],
            "beta": 1000.0,
            "expected_code": "INVALID_WEIGHTS",
        },
    }


def mascaras_fx07() -> dict[str, NDArray[np.bool_]]:
    """Entradas aisladas de extraccion de superficie, no resultados de SOR."""
    truncated = np.zeros((4, 4, 4), dtype=np.bool_)
    truncated[0:2, 1:3, 1:3] = True
    return {
        "empty": np.zeros((4, 4, 4), dtype=np.bool_),
        "full": np.ones((4, 4, 4), dtype=np.bool_),
        "truncated": truncated,
        "thin": np.ones((1, 4, 4), dtype=np.bool_),
    }


def arreglo_fx07() -> dict[str, object]:
    """ArrayDTO truncado: cuatro bytes declarados, un solo bloque Base64."""
    return {"dtype": "uint8", "shape": [2, 2], "order": "C", "encoding": "base64", "data": "AAEC"}
