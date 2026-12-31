import os
import tempfile

# Antes de importar la app: los tests nunca usan la base real
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["CODIGO_REGISTRO"] = ""
