"""Consulta do diário em HTML. Cada requisição usa sua própria conexão SQLite."""
import json
import sqlite3
from contextlib import closing
from datetime import date, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from . import email_filters, weekly
from .store import connect, home

MONTHS = 'janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro'.split()
TYPES = {'email': 'E-mail', 'reuniao': 'Agenda', 'transcricao': 'Notas de reunião',
         'diario': 'Diário', 'anamnese': 'Anamnese', 'resultado': 'Resultado', 'ciclo': 'Ciclo',
         'hipotese': 'Hipótese', 'previsao': 'Previsão', 'avaliacao': 'Avaliação', 'orientacao': 'Orientação'}
STYLE = Path(__file__).with_name('painel.css')


def week_start(day):
    return day - timedelta(days=day.weekday())


def day_label(day):
    return f'{day.day} de {MONTHS[day.month - 1]} de {day.year}'


def week_label(start):
    end = start + timedelta(days=6)
    if start.month == end.month:
        return f'{start.day} a {day_label(end)}'
    prefix = day_label(start) if start.year != end.year else f'{start.day} de {MONTHS[start.month - 1]}'
    return f'{prefix} a {day_label(end)}'


def record_url(key, start):
    return '/registro?' + escape(urlencode({'id': key, 'semana': start.isoformat()}))


def page(title, content):
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · ASTRA</title><link rel="stylesheet" href="/painel.css"></head>
<body><a class="skip" href="#conteudo">Pular para o conteúdo</a>
<header><div class="shell mast"><a class="brand" href="/" aria-label="ASTRA, panorama semanal">
<span class="star" aria-hidden="true">✳</span> ASTRA</a><span class="identity">Diário pessoal</span></div></header>
<main class="shell" id="conteudo">{content}</main></body></html>"""


def entry_card(row, start):
    day = date.fromisoformat(row['data'])
    excerpt = ' '.join(row['texto'].split())
    if len(excerpt) > 160:
        excerpt = excerpt[:157].rsplit(' ', 1)[0] + '…'
    return f"""<li><a class="entry" href="{record_url(row['id'], start)}">
    <div class="entry-main"><div class="meta"><time datetime="{day}">{day:%d/%m}</time>
    <span aria-hidden="true">·</span> {escape(TYPES[row['tipo']])}</div>
    <h3>{escape(row['titulo'])}</h3><p>{escape(excerpt)}</p></div>
    <span class="arrow" aria-hidden="true">↗</span></a></li>"""


def week_page(db, start):
    rows = weekly.period_records(db, start)
    count = '1 registro' if len(rows) == 1 else f'{len(rows)} registros'
    groups = []
    for heading, kinds in weekly.GROUPS:
        entries = ''.join(entry_card(r, start) for r in rows if r['tipo'] in kinds)
        if entries:
            groups.append(f'<section class="group"><h2>{heading}</h2><ul class="entries">{entries}</ul></section>')
    if not rows:
        rules = email_filters.preferences(db)
        latest_link = ''
        for item in db.execute('SELECT dia, tipo, conteudo FROM registro ORDER BY dia DESC'):
            if item['tipo'] != 'email' or email_filters.matches(json.loads(item['conteudo']), rules):
                latest = week_start(date.fromisoformat(item['dia']))
                latest_link = f' <a href="/?semana={latest}">Ver a última semana com registros</a>'
                break
        groups.append(f'<p class="empty">Ainda não há registros visíveis nesta semana.{latest_link}</p>')
    prior = start - timedelta(days=7) if start > date.min + timedelta(days=6) else None
    following = start + timedelta(days=7) if start <= date.max - timedelta(days=13) else None
    links = []
    for day, label in ((prior, '← Anterior'), (following, 'Próxima →')):
        if day:
            links.append(f'<a href="/?semana={day}">{label}</a>')
    questions = []
    focus = weekly.focus_question(rows)
    if focus:
        question, _ = focus
        questions.append(f'<section class="note"><h2>Questão da semana</h2><p>{escape(question)}</p></section>')
    if rows and not any(r['tipo'] == 'resultado' for r in rows):
        questions.append(f'<section class="note"><h2>Para o diário</h2><p>{weekly.JOURNAL_QUESTION}</p></section>')
    return page('Panorama semanal', f"""
    <div class="heading"><h1>Panorama semanal</h1>
    <p class="period">{week_label(start)} <span>·</span> {count}</p></div>
    <div class="layout"><aside><section class="controls">
    <form method="get" action="/"><label for="semana">Escolher semana</label>
    <div class="choose"><input type="date" id="semana" name="semana" value="{start}" required>
    <button type="submit">Ver</button></div></form>
    <nav aria-label="Navegar por semanas">{''.join(links)}</nav></section>{''.join(questions)}</aside>
    <div class="groups">{''.join(groups)}</div></div>""")


def record_page(db, key, start):
    result = db.execute('SELECT conteudo FROM registro WHERE id=?', (key,)).fetchone()
    if result is None:
        return None
    row = json.loads(result[0])
    sources = []
    for source in db.execute("""
        SELECT r.id, r.conteudo FROM evidencia e JOIN registro r ON r.id=e.fonte
        WHERE e.registro=? ORDER BY r.dia, r.id
    """, (key,)):
        source_title = json.loads(source[1])['titulo']
        sources.append(f'<li><a href="{record_url(source[0], start)}">{escape(source_title)}</a></li>')
    details = f'<dl><dt>Origem</dt><dd>{escape(row["origem"])}</dd>'
    if row['entidades']:
        names = ', '.join(escape(e['nome']) for e in row['entidades'])
        details += f'<dt>Entidades associadas</dt><dd>{names}</dd>'
    details += '</dl>'
    if sources:
        details += f'<h2>Fontes citadas</h2><ul class="sources">{"".join(sources)}</ul>'
    return page(row['titulo'], f"""
    <a class="back" href="/?semana={start}">← Voltar ao panorama</a>
    <article class="reading"><div class="meta">{escape(TYPES[row['tipo']])}
    <span aria-hidden="true">·</span> {day_label(date.fromisoformat(row['data']))}</div>
    <h1>{escape(row['titulo'])}</h1><div class="body-text">{escape(row['texto'])}</div>
    <section class="details">{details}</section></article>""")


class PanelHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        route = urlsplit(self.path)
        if route.path == '/painel.css':
            self.reply(200, STYLE.read_bytes(), 'text/css')
            return
        if route.path not in {'/', '/registro'}:
            self.problem(404, 'Página não encontrada')
            return
        params = parse_qs(route.query)
        try:
            start = week_start(date.fromisoformat(params.get('semana', [date.today().isoformat()])[0]))
            if start > date.max - timedelta(days=6):
                raise ValueError
        except (ValueError, OverflowError):
            self.problem(400, 'Escolha uma data válida')
            return
        with closing(sqlite3.connect(self.server.db_uri, uri=True)) as db:
            db.row_factory = sqlite3.Row
            if route.path == '/':
                html = week_page(db, start)
            else:
                html = record_page(db, params.get('id', [''])[0], start)
        if html is None:
            self.problem(404, 'Registro não encontrado')
        else:
            self.reply(200, html.encode(), 'text/html')

    def problem(self, status, title):
        html = page(title, f'<h1>{title}</h1><a class="back" href="/">Voltar ao panorama</a>')
        self.reply(status, html.encode(), 'text/html')

    def reply(self, status, body, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'self'; form-action 'self'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code='-', size='-'):
        # IDs do diário podem conter endereços de e-mail.
        self.log_message('%s %s', self.command, code)


def serve(host, port):
    with closing(connect()):
        pass  # Prepara o banco e atualiza o esquema uma vez, antes de aceitar consultas.
    with ThreadingHTTPServer((host, port), PanelHandler) as server:
        server.db_uri = (home() / 'astra.sqlite3').resolve().as_uri() + '?mode=ro'
        print(f'ASTRA em http://{host}:{server.server_port}', flush=True)
        server.serve_forever()
