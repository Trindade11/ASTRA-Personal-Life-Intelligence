from collections import Counter
from datetime import timedelta

from . import email_filters
from .store import records


def overview(db, start):
    end = start + timedelta(days=6)
    rules = email_filters.preferences(db)
    rows = [r for r in records(db, start, end) if r['tipo'] != 'email' or email_filters.matches(r, rules)]
    output = [f'# Panorama de {start:%d/%m/%Y} a {end:%d/%m/%Y}']
    if not rows:
        return '\n\n'.join([*output, 'Ainda não há registros neste período.'])
    evidence = [r for r in rows if r['tipo'] in {'email', 'reuniao', 'transcricao', 'diario', 'resultado'}]
    projects = Counter(e['nome'] for r in evidence for e in r['entidades']
                       if e['tipo'] in {'projeto', 'oportunidade', 'produto'})
    if projects:
        key, count = projects.most_common(1)[0]
        ids = ', '.join(r['id'] for r in evidence if any(e['nome'] == key for e in r['entidades']))
        output.append(f'**Questão da semana**\n\n{key} aparece em {count} registro(s). '
                      f'Que resultado concreto esses contatos já produziram? [{ids}]')
    groups = [
        ('O que chegou por e-mail', {'email'}),
        ('O que apareceu na agenda', {'reuniao'}),
        ('O que foi registrado nas reuniões', {'transcricao'}),
        ('O que você relatou', {'anamnese', 'diario', 'resultado'}),
        ('Hipóteses e previsões registradas', {'hipotese', 'previsao'}),
        ('Leitura simbólica do período', {'ciclo'}),
        ('Orientações em aberto', {'orientacao'}),
        ('O que a revisão mostrou', {'avaliacao'}),
    ]
    for title, kinds in groups:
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
        output.append('**Para o diário**\n\nQue conversa teve um desfecho verificável nesta semana?')
    return '\n\n'.join(output)
