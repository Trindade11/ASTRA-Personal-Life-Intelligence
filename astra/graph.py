import json
import os
from urllib.parse import quote, urlsplit

from .store import CATEGORIES, home, records

CONSTRAINTS = [
    'CREATE CONSTRAINT astra_registro IF NOT EXISTS FOR (n:AstraRegistro) REQUIRE n.id IS UNIQUE',
    'CREATE CONSTRAINT astra_entidade IF NOT EXISTS FOR (n:AstraEntidade) REQUIRE n.chave IS UNIQUE',
]
NODES = """
UNWIND $rows AS r
MERGE (n:AstraRegistro {id:r.id})
SET n.tipo=r.tipo, n.categoria=r.categoria, n.data=date(r.data), n.titulo=r.titulo,
    n.origem=r.origem, n.criadoEm=datetime(r.criado_em), n.atualizadoEm=datetime(r.atualizado_em)
WITH n, r
OPTIONAL MATCH (n)-[old:TRATA_DE]->(:AstraEntidade)
WITH n, r, collect(old) AS olds
FOREACH (edge IN olds | DELETE edge)
FOREACH (e IN r.entidades |
    MERGE (ent:AstraEntidade {chave:e.chave})
    SET ent.tipo=e.tipo, ent.nome=e.nome
    MERGE (n)-[:TRATA_DE]->(ent))
"""
EDGES = """
UNWIND $rows AS r
MATCH (n:AstraRegistro {id:r.id})
OPTIONAL MATCH (n)-[old:CITA]->(:AstraRegistro)
WITH n, r, collect(old) AS olds
FOREACH (edge IN olds | DELETE edge)
WITH n, r
UNWIND r.fontes AS f
MATCH (src:AstraRegistro {id:f})
MERGE (n)-[:CITA]->(src)
"""


def write(tx, rows):
    tx.run(NODES, rows=rows).consume()
    tx.run(EDGES, rows=rows).consume()


def connection_settings():
    keys = ('NEO4J_URI', 'NEO4J_USERNAME', 'NEO4J_PASSWORD', 'NEO4J_DATABASE')
    settings = {key: os.environ[key] for key in keys if key in os.environ}
    if not settings:
        path = home() / 'aura.txt'
        if path.is_file():
            for line in path.read_text(encoding='utf-8-sig').splitlines():
                key, sep, value = line.partition('=')
                if sep and key.strip() in keys:
                    settings[key.strip()] = value.strip()
            address = urlsplit(settings.get('NEO4J_URI', ''))
            if not aura_host(address):
                raise ValueError('O arquivo aura.txt deve indicar um endereço seguro do Neo4j Aura.')
    if not all(settings.get(key) for key in keys[:3]):
        raise ValueError('Configure as variáveis NEO4J ou guarde o TXT do Aura como aura.txt na pasta do diário.')
    return settings


def aura_host(address):
    return (address.scheme == 'neo4j+s' and address.hostname
            and address.hostname.endswith('.databases.neo4j.io') and address.port in (None, 7687)
            and not (address.username or address.password or address.query or address.fragment)
            and address.path in ('', '/'))


def sync_https(host, database, auth, rows):
    import requests

    url = f'https://{host}/db/{quote(database, safe="")}/query/v2'
    statements = [(q, {}) for q in CONSTRAINTS]
    # Ambas as fases da projeção pertencem à mesma transação.
    statements.append((f'CALL () {{ {NODES} }} CALL () {{ {EDGES} }} RETURN size($rows)', {'rows': rows}))
    with requests.Session() as http:
        for statement, params in statements:
            result = http.post(url, auth=auth, json={'statement': statement, 'parameters': params},
                               timeout=(10, 90), allow_redirects=False)
            if result.status_code not in (200, 202):
                raise RuntimeError(f'O Neo4j Aura respondeu HTTP {result.status_code}.')
            payload = result.json()
            if payload.get('errors'):
                raise RuntimeError('Neo4j Aura: ' + payload['errors'][0].get('code', 'erro de consulta'))
        if payload.get('data', {}).get('values') != [[len(rows)]]:
            raise RuntimeError('A resposta do Aura não confirmou a contagem da projeção.')


def sync(db):
    settings = connection_settings()
    uri = settings['NEO4J_URI']
    auth = (settings['NEO4J_USERNAME'], settings['NEO4J_PASSWORD'])
    database = settings.get('NEO4J_DATABASE') or 'neo4j'
    rows = []
    for r in records(db):
        r.pop('texto')  # O grafo recebe o índice de contexto. O teor integral fica no diário local.
        r['categoria'] = CATEGORIES[r['tipo']]
        for e in r['entidades']:
            e['chave'] = json.dumps([e['tipo'], e['nome'].casefold()], ensure_ascii=False)
        rows.append(r)
    address = urlsplit(uri)
    if aura_host(address):
        sync_https(address.hostname, database, auth, rows)
        return len(rows)
    from neo4j import GraphDatabase
    with GraphDatabase.driver(uri, auth=auth) as driver:
        driver.verify_connectivity()
        with driver.session(database=database) as session:
            for query in CONSTRAINTS:
                session.run(query).consume()
            session.execute_write(write, rows)
    return len(rows)
