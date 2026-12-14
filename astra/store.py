"""Registros locais, com identidade estável e origem explícita."""
import json
import os
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

CATEGORIES = {
    'email': 'observado', 'reuniao': 'observado', 'transcricao': 'observado',
    'diario': 'relatado', 'anamnese': 'relatado', 'resultado': 'relatado',
    'ciclo': 'interpretacao', 'hipotese': 'hipotese', 'previsao': 'hipotese',
    'avaliacao': 'avaliacao', 'orientacao': 'recomendacao',
}
SOURCES = {'email', 'reuniao', 'transcricao'}
ENTITY_TYPES = {'pessoa', 'organizacao', 'projeto', 'produto', 'oportunidade', 'objetivo', 'tema'}


def home():
    return Path(os.environ.get('ASTRA_HOME', 'dados')).expanduser()


def connect():
    folder = home()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(folder / 'astra.sqlite3', timeout=20)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript("""
        CREATE TABLE IF NOT EXISTS registro (
            id TEXT PRIMARY KEY, tipo TEXT NOT NULL, dia TEXT NOT NULL, conteudo TEXT NOT NULL,
            criado_em TEXT NOT NULL, atualizado_em TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS registro_dia ON registro(dia);
        CREATE TABLE IF NOT EXISTS filtro_email (
            id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, chave TEXT NOT NULL,
            valor TEXT NOT NULL, ativo INTEGER NOT NULL, UNIQUE(tipo, chave)
        );
        CREATE TABLE IF NOT EXISTS evidencia (
            registro TEXT NOT NULL REFERENCES registro(id),
            fonte TEXT NOT NULL REFERENCES registro(id),
            PRIMARY KEY (registro, fonte)
        );
    """)
    return db


def required(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'Campo obrigatório de texto: {key}')
    return value.strip()


def normalize(obj):
    if not isinstance(obj, dict):
        raise ValueError('Cada registro precisa ser um objeto JSON.')
    row = {k: required(obj, k) for k in ('id', 'tipo', 'data', 'titulo', 'texto', 'origem')}
    if row['tipo'] not in CATEGORIES:
        raise ValueError(f"Tipo desconhecido: {row['tipo']}")
    row['data'] = date.fromisoformat(row['data']).isoformat()
    refs = obj.get('fontes', [])
    entities = obj.get('entidades', [])
    if not isinstance(refs, list) or any(not isinstance(x, str) or not x for x in refs):
        raise ValueError('fontes precisa ser uma lista de identificadores.')
    row['fontes'] = sorted(set(refs))
    if row['id'] in refs:
        raise ValueError('O registro não pode ser sua própria fonte.')
    if not isinstance(entities, list) or not all(isinstance(e, dict) for e in entities):
        raise ValueError('entidades precisa ser uma lista de objetos.')
    keys = set()
    for entity in entities:
        kind, name = required(entity, 'tipo'), required(entity, 'nome')
        if kind not in ENTITY_TYPES:
            raise ValueError(f'Tipo de entidade desconhecido: {kind}')
        keys.add((kind, name))
    row['entidades'] = [dict(tipo=k, nome=n) for k, n in sorted(keys)]
    if row['tipo'] in {'avaliacao', 'orientacao'} and not refs:
        raise ValueError('Avaliações e orientações precisam citar fontes.')
    return row


def save(db, items):
    """Uma importação é uma transação. Referências podem vir depois no mesmo lote."""
    rows = [normalize(item) for item in items]
    now = datetime.now(timezone.utc).isoformat()
    changes = 0
    with db:
        db.execute('BEGIN IMMEDIATE')
        for row in rows:
            prev = db.execute('SELECT tipo, conteudo FROM registro WHERE id=?', (row['id'],)).fetchone()
            if prev and row['tipo'] == 'transcricao' and row['id'].startswith('gdrive:'):
                # A pasta pode redescobrir um documento fora da janela do evento já vinculado.
                earlier = json.loads(prev['conteudo'])
                if earlier['fontes']:
                    row['data'] = min(earlier['data'], row['data']) if row['fontes'] else earlier['data']
                    row['fontes'] = sorted(set(row['fontes'] + earlier['fontes']))
                    row['entidades'] = normalize(dict(row, entidades=row['entidades'] + earlier['entidades']))['entidades']
            data = json.dumps(row, ensure_ascii=False, sort_keys=True)
            if prev and prev['conteudo'] == data:
                continue
            if prev and (prev['tipo'] != row['tipo'] or row['tipo'] not in SOURCES):
                raise ValueError(f"ID já registrado: {row['id']}. Use outro ID para uma revisão.")
            db.execute("""
                INSERT INTO registro VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    dia=excluded.dia, conteudo=excluded.conteudo, atualizado_em=excluded.atualizado_em
            """, (row['id'], row['tipo'], row['data'], data, now, now))
            changes += 1
        for row in rows:
            refs = row['fontes']
            for ref in refs:
                if not db.execute('SELECT 1 FROM registro WHERE id=?', (ref,)).fetchone():
                    raise ValueError(f'Fonte ausente: {ref}')
            if row['tipo'] == 'avaliacao':
                kinds = {r[0] for ref in refs for r in db.execute('SELECT tipo FROM registro WHERE id=?', (ref,))}
                if not ('previsao' in kinds and kinds & {'resultado', 'diario', *SOURCES}):
                    raise ValueError('A avaliação deve citar uma previsão e um registro do ocorrido.')
            db.execute('DELETE FROM evidencia WHERE registro=?', (row['id'],))
            db.executemany('INSERT INTO evidencia VALUES (?, ?)', [(row['id'], ref) for ref in refs])
    return changes


def records(db, start=None, end=None):
    sql = 'SELECT conteudo, criado_em, atualizado_em FROM registro'
    args = []
    if start and end:
        sql += ' WHERE dia BETWEEN ? AND ?'
        args = [start.isoformat(), end.isoformat()]
    for result in db.execute(sql + ' ORDER BY dia, id', args):
        yield dict(json.loads(result['conteudo']), criado_em=result['criado_em'], atualizado_em=result['atualizado_em'])
