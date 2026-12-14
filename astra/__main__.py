import argparse
import json
import os
import sys
from contextlib import closing
from datetime import date
from pathlib import Path
from uuid import uuid4

from . import email_filters, google_read, graph, weekly
from .store import connect, home, save


def cli():
    parser = argparse.ArgumentParser(prog='python -m astra', description='Diário pessoal e panorama semanal.')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('iniciar', help='Inicializar o armazenamento local')
    put = sub.add_parser('importar', help='Importar registro ou lista de registros JSON')
    put.add_argument('arquivo', type=Path)
    daily = sub.add_parser('diario', help='Registrar um relato. O texto é lido da entrada padrão.')
    daily.add_argument('--data', type=date.fromisoformat, default=date.today())
    daily.add_argument('--titulo', required=True)
    daily.add_argument('--projeto', action='append', default=[])
    daily.add_argument('--fonte', action='append', default=[])
    week = sub.add_parser('semana', help='Panorama dos sete dias a partir da data informada')
    week.add_argument('--inicio', type=date.fromisoformat, required=True)
    show = sub.add_parser('ver', help='Abrir um registro pelo ID citado no panorama')
    show.add_argument('id')
    filters = sub.add_parser('filtros', help='Escolher os e-mails que entram no diário e no panorama')
    actions = filters.add_subparsers(dest='action', required=True)
    add = actions.add_parser('marcar')
    add.add_argument('tipo', choices=email_filters.KINDS)
    add.add_argument('texto')
    remove = actions.add_parser('desmarcar')
    remove.add_argument('id', type=int)
    actions.add_parser('listar')
    google = sub.add_parser('coletar', help='Ler uma fonte Google autorizada neste computador')
    google.add_argument('fonte', choices=google_read.SCOPES)
    google.add_argument('--de', required=True, type=date.fromisoformat)
    google.add_argument('--ate', required=True, type=date.fromisoformat)
    google.add_argument('--fuso', default='America/Sao_Paulo')
    google.add_argument('--consulta', default='', help='Expressão de busca do Gmail')
    google.add_argument('--incluir-pasta-meet', action='store_true',
                        help='Incluir Google Docs criados no período nas pastas Meet Recordings')
    panel = sub.add_parser('painel', help='Consultar o diário no navegador')
    panel.add_argument('--host', default='127.0.0.1')
    panel.add_argument('--porta', type=int, default=3000)
    sub.add_parser('grafo', help='Enviar o índice local ao Neo4j pessoal configurado')
    return parser.parse_args()


def main():
    args = cli()
    os.umask(0o077)
    if args.command == 'painel':
        from .web import serve
        serve(args.host, args.porta)
        return
    with closing(connect()) as db:
        if args.command == 'iniciar':
            print(f'Diário disponível em {home().resolve()}')
        elif args.command == 'importar':
            payload = json.loads(args.arquivo.read_text(encoding='utf-8'))
            changes = save(db, payload if isinstance(payload, list) else [payload])
            print(f'Registros novos ou atualizados: {changes}')
        elif args.command == 'diario':
            if sys.stdin.isatty():
                print('Escreva seu relato e encerre a entrada com Ctrl+D (Windows: Ctrl+Z e Enter).', file=sys.stderr)
            key = 'diario:' + uuid4().hex
            row = dict(id=key, tipo='diario', data=args.data.isoformat(), titulo=args.titulo,
                       texto=sys.stdin.read(), origem='diario-pessoal', fontes=args.fonte,
                       entidades=[{'tipo': 'projeto', 'nome': p} for p in args.projeto])
            save(db, [row])
            print(key)
        elif args.command == 'semana':
            print(weekly.overview(db, args.inicio))
        elif args.command == 'ver':
            row = db.execute('SELECT conteudo, criado_em FROM registro WHERE id=?', (args.id,)).fetchone()
            if row is None:
                raise ValueError('Registro não encontrado.')
            print(json.dumps(dict(json.loads(row['conteudo']), registrado_em=row['criado_em']),
                             ensure_ascii=False, indent=2))
        elif args.command == 'filtros':
            if args.action == 'marcar':
                email_filters.mark(db, args.tipo, args.texto)
            elif args.action == 'desmarcar':
                email_filters.unmark(db, args.id)
            for f in db.execute('SELECT id, tipo, valor, ativo FROM filtro_email ORDER BY id'):
                status = 'marcado' if f['ativo'] else 'desmarcado'
                print(f"{f['id']} · {f['tipo']} · {f['valor']} ({status})")
            if email_filters.preferences(db) is None:
                print('Nenhum filtro cadastrado.')
        elif args.command == 'coletar':
            if args.consulta and args.fonte != 'email':
                raise ValueError('--consulta só se aplica ao Gmail.')
            if args.incluir_pasta_meet and args.fonte != 'reunioes':
                raise ValueError('--incluir-pasta-meet só se aplica às reuniões.')
            query = args.consulta
            rules = None
            if args.fonte == 'email':
                rules = email_filters.preferences(db)
                query = email_filters.gmail_query(rules, query)
            items = google_read.collect(args.fonte, args.de, args.ate, args.fuso, query, args.incluir_pasta_meet)
            if rules is not None:
                items = [item for item in items if email_filters.matches(item, rules)]
            print(f'Registros novos ou atualizados: {save(db, items)}')
        elif args.command == 'grafo':
            print(f'Registros projetados no Neo4j: {graph.sync(db)}')


if __name__ == '__main__':
    try:
        main()
    except ModuleNotFoundError as err:
        sys.exit(f'Dependência ausente ({err.name}). Execute python -m pip install -r requirements.txt.')
    except (ValueError, OSError, RuntimeError, KeyError) as err:
        sys.exit(f'ASTRA: {err}')
