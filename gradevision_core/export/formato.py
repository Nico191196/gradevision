"""Cómo se escriben los resultados en planillas e informes."""


def formatear_nota(nota):
    """7.5 -> '7,5'; 10.0 -> '10'."""
    return f"{nota:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def texto_marcada(marcada):
    if marcada is None:
        return "En blanco"
    return "Más de una" if marcada == "multiple" else marcada
