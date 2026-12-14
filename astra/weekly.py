from collections import Counter
from datetime import timedelta

from . import email_filters
from .store import records


GROUPS = [
    ('O que chegou por e-mail', {'email'}),
    ('O que apareceu na agenda', {'reuniao'}),
    ('O que foi registrado nas reuniões', {'transcricao'}),
    ('O que você relatou', {'anamnese', 'diario', 'resultado'}),
    ('Hipóteses e previsões registradas', {'hipotese', 'previsao'}),
    ('Leitura simbólica do período', {'ciclo'}),
    ('Orientações em aberto', {'orientacao'}),
    ('O que a revisão mostrou', {'avaliacao'}),
]

JOURNAL_QUESTION = 'Que conversa teve um desfecho verificável nesta semana?'


def period_records(db, start):
    end = start + timedelta(days=6)
    rules = email_filters.preferences(db)
    return [r for r in records(db, start, end) if r['tipo'] != 'email' or email_filters.matches(r, rules)]


def focus_question(rows):
    evidence = [r for r in rows if r['tipo'] in {'email', 'reuniao', 'transcricao', 'diario', 'resultado'}]
    projects = Counter(e['nome'] for r in evidence for e in r['entidades']
                       if e['tipo'] in {'projeto', 'oportunidade', 'produto'})
    if projects:
        key, count = projects.most_common(1)[0]
        ids = ', '.join(r['id'] for r in evidence if any(e['nome'] == key for e in r['entidades']))
        return (f'{key} aparece em {count} registro(s). Que resultado concreto esses contatos já produziram?', ids)
    return None


def overview(db, start):
    end = start + timedelta(days=6)
    rows = period_records(db, start)
    output = [f'# Panorama de {start:%d/%m/%Y} a {end:%d/%m/%Y}']
    if not rows:
        return '\n\n'.join([*output, 'Ainda não há registros neste período.'])
    focus = focus_question(rows)
    if focus:
        question, ids = focus
        output.append(f'**Questão da semana**\n\n{question} [{ids}]')
    for title, kinds in GROUPS:
        items = [r for r in rows if r['tipo'] in kinds]
        if not items:
            continue
        output.append('## ' + title)
        lines = []
        for r in items:
            refs = ', '.join([r['id'], *r['fontes']])
            detail = ''
            if r['tipo'] != 'reuniao':
                excerpt = ' '.join(r['texto'].split())
                if r['tipo'] in {'email', 'transcricao'} and len(excerpt) > 220:
                    excerpt = excerpt[:217].rsplit(' ', 1)[0] + '…'
                detail = ' — ' + excerpt
            lines.append(f"- {r['data']} · {r['titulo']}{detail} [{refs}]")
        output.append('\n'.join(lines))
    if not any(r['tipo'] == 'resultado' for r in rows):
        output.append('**Para o diário**\n\n' + JOURNAL_QUESTION)
    return '\n\n'.join(output)
