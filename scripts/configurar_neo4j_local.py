"""Cria a configuração privada de uma instância Community local do ASTRA."""
import os
import secrets
from pathlib import Path

folder = Path('dados')
folder.mkdir(parents=True, exist_ok=True, mode=0o700)
target = folder / 'neo4j.env'
try:
    fd = os.open(target, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600)
except FileExistsError:
    print(f'Configuração existente em {target}.')
else:
    with os.fdopen(fd, 'w') as f:
        f.write('NEO4J_URI=bolt://127.0.0.1:17687\nNEO4J_USERNAME=neo4j\n')
        f.write(f'NEO4J_PASSWORD={secrets.token_urlsafe(32)}\n')
    print(f'Configuração criada em {target}.')
