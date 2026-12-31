import pytest

from gradevision_core.grading.scoring import clasificar


@pytest.mark.parametrize("rellenos, esperado", [
    ([0.0, 0.0, 0.7, 0.0], ("C", False)),
    ([0.0, 0.05, 0.0, 0.0], (None, False)),          # en blanco
    ([0.7, 0.6, 0.0, 0.0], ("multiple", True)),       # marcó dos
    ([0.7, 0.15, 0.0, 0.0], ("A", True)),             # una clara y otra a medio borrar
    ([0.0, 0.15, 0.0, 0.0], ("B", True)),             # una sola marca muy tenue
    ([0.15, 0.15, 0.0, 0.0], (None, True)),
    ([0.7, 0.7, 0.7, 0.7], ("multiple", True)),
])
def test_clasificar(rellenos, esperado):
    assert clasificar(rellenos) == esperado
