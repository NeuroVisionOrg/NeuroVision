"""Límite público de la capa de Métodos Numéricos.

Control solo debe importar desde este módulo. ``resolver_sor`` resuelve el mismo
contrato algebraico en 2D y 3D (``docs/contratos.md``, sección 4.4).
"""

from capa_4_metodos.sor import resolver_sor

__all__ = ["resolver_sor"]
