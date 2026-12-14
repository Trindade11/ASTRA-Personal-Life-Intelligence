"""Preferências do diário para buscas no Gmail e para e-mails já importados."""
import re
import unicodedata

KINDS = ('tema', 'assunto', 'titulo')


def words(text):
    normalized = unicodedata.normalize('NFC', text).casefold()
    return ' '.join(re.findall(r'[^\W_]+', normalized))


def title_key(text):
    return ' '.join(unicodedata.normalize('NFC', text).casefold().split())


def mark(db, kind, text):
    value = ' '.join(text.split())
    if kind not in KINDS or not words(value):
        raise ValueError('Escolha um tipo de filtro e forneça ao menos uma palavra ou número.')
    key = title_key(value) if kind == 'titulo' else words(value)
    with db:
        db.execute("""
            INSERT INTO filtro_email(tipo, chave, valor, ativo) VALUES (?, ?, ?, 1)
            ON CONFLICT(tipo, chave) DO UPDATE SET valor=excluded.valor, ativo=1
        """, (kind, key, value))


def unmark(db, number):
    with db:
        if not db.execute('UPDATE filtro_email SET ativo=0 WHERE id=?', (number,)).rowcount:
            raise ValueError('Nenhum filtro com esse ID.')


def preferences(db):
    rows = list(db.execute('SELECT id, tipo, valor, ativo FROM filtro_email ORDER BY id'))
    # None identifica um diário que nunca teve filtros e conserva o panorama legado.
    return [row for row in rows if row['ativo']] if rows else None


def gmail_query(rules, extra=''):
    if rules == []:
        raise ValueError('Todos os filtros estão desmarcados. Marque um tema, assunto ou título.')
    if rules is None:
        if not extra.strip():
            raise ValueError('Marque um filtro com "filtros marcar" ou informe uma busca com --consulta.')
        return extra.strip()
    terms = []
    for rule in rules:
        field = '' if rule['tipo'] == 'tema' else 'subject:'
        terms.append(f'{field}"{words(rule["valor"])}"')
    search = '{' + ' '.join(terms) + '}'
    return f'{search} ({extra.strip()})' if extra.strip() else search


def matches(row, rules):
    if rules is None:
        return True
    subject = ' ' + words(row['titulo']) + ' '
    body = None
    for rule in rules:
        if rule['tipo'] == 'titulo':
            if title_key(rule['valor']) == title_key(row['titulo']):
                return True
            continue
        phrase = ' ' + words(rule['valor']) + ' '
        if phrase in subject:
            return True
        if rule['tipo'] == 'tema':
            if body is None:
                body = ' ' + words(row['texto']) + ' '
            if phrase in body:
                return True
    return False
