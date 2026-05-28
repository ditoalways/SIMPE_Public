"""
Genera un hash bcrypt para actualizar la contraseña de un usuario en phpMyAdmin.

Uso (desde la carpeta del proyecto):
  python scripts/generar_hash_contrasena.py "TuNuevaContrasena123"

Luego en phpMyAdmin → tabla usuarios → Editar fila → pegar el hash en contrasena_hash.
No es posible ver la contraseña actual: solo está el hash (seguridad).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from simpe_crypto import hash_password  # noqa: E402


def main() -> None:
    if len(sys.argv) < 2:
        print('Indica la contraseña: python scripts/generar_hash_contrasena.py "MiClave"')
        sys.exit(1)
    plain = sys.argv[1]
    print(hash_password(plain))


if __name__ == "__main__":
    main()
