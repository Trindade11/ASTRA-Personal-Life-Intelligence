"""Leitura da conta Google escolhida pelo usuário. Todos os escopos são de leitura."""
import base64
import os
import re
import tempfile
from datetime import datetime, time, timedelta
from email.message import Message
from email.utils import getaddresses
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from .store import home

BASE = 'https://www.googleapis.com'
GMAIL = 'https://gmail.googleapis.com/gmail/v1/users/me'
DOC = 'application/vnd.google-apps.document'
SCOPES = {
    'email': ['https://www.googleapis.com/auth/gmail.readonly'],
    'reunioes': ['https://www.googleapis.com/auth/calendar.events.readonly',
                 'https://www.googleapis.com/auth/drive.readonly'],
}
NOTES = re.compile(r'transcri[çpc]|transcript|\bgemini\b', re.IGNORECASE)


def session(source):
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    scopes = SCOPES[source]
    folder = home()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    token = folder / f'token-{source}.json'
    credentials = Credentials.from_authorized_user_file(str(token), scopes) if token.exists() else None
    if not credentials or not credentials.valid:
        if credentials and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            client = Path(os.environ.get('GOOGLE_CLIENT_FILE', folder / 'google-client.json'))
            flow = InstalledAppFlow.from_client_secrets_file(str(client), scopes)
            credentials = flow.run_local_server(port=0, host='127.0.0.1')
        with tempfile.NamedTemporaryFile(mode='w', dir=folder, delete=False) as f:
            f.write(credentials.to_json())
        os.replace(f.name, token)
    return AuthorizedSession(credentials)


def response(http, url, params=None):
    reply = http.get(url, params=params, timeout=45)
    if not reply.ok:
        raise RuntimeError(f'Google retornou HTTP {reply.status_code}. Verifique as APIs, os escopos e o acesso à fonte.')
    return reply


def pages(http, url, params, key):
    params = dict(params)
    while True:
        data = response(http, url, params).json()
        yield from data.get(key, [])
        if not data.get('nextPageToken'):
            return
        params['pageToken'] = data['nextPageToken']


class HtmlText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.text = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.hidden += 1
        elif tag in {'br', 'p', 'div', 'li', 'tr'}:
            self.text.append('\n')

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def body_text(part):
    head = {h['name'].lower(): h['value'] for h in part.get('headers', [])}
    if part.get('filename') or head.get('content-disposition', '').lower().startswith('attachment'):
        return ''
    mime = part.get('mimeType', '')
    if mime.startswith('multipart/'):
        children = part.get('parts', [])
        if mime == 'multipart/alternative':
            children = sorted(children, key=lambda p: p.get('mimeType') != 'text/plain')
            return next((s for p in children if (s := body_text(p))), '')
        return '\n'.join(filter(None, (body_text(p) for p in children)))
    encoded = part.get('body', {}).get('data', '')
    if mime not in {'text/plain', 'text/html'} or not encoded:
        return ''
    header = Message()
    header['Content-Type'] = head.get('content-type', mime)
    data = base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4))
    try:
        text = data.decode(header.get_content_charset() or 'utf-8', errors='replace')
    except LookupError:
        text = data.decode('utf-8', errors='replace')
    if mime == 'text/html':
        html = HtmlText()
        html.feed(text)
        text = ''.join(html.text)
    return text.strip()


def people(addresses):
    return [{'tipo': 'pessoa', 'nome': email.casefold()} for _, email in getaddresses(addresses) if '@' in email]


def emails(http, start, stop, query):
    account = response(http, GMAIL + '/profile').json()['emailAddress'].casefold()
    # Gmail trata after como limite exclusivo. O filtro de internalDate abaixo decide a fronteira exata.
    params = {'q': f'after:{int(start.timestamp()) - 1} before:{int(stop.timestamp())} {query}'.strip(),
              'maxResults': 100}
    for item in pages(http, GMAIL + '/messages', params, 'messages'):
        mid = item['id']
        msg = response(http, GMAIL + '/messages/' + quote(mid, safe=''), {'format': 'full'}).json()
        when = datetime.fromtimestamp(int(msg['internalDate']) / 1000, start.tzinfo)
        if not start <= when < stop:
            continue
        fields = {h['name'].lower(): h['value'] for h in msg['payload'].get('headers', [])}
        yield dict(id=f'gmail:{account}:{mid}', tipo='email', data=when.date().isoformat(),
                   titulo=fields.get('subject') or 'E-mail sem assunto',
                   texto=body_text(msg['payload']) or msg.get('snippet') or '(Sem texto disponível)',
                   origem=f'gmail:{account}:message/{mid}',
                   entidades=people([fields.get(k, '') for k in ('from', 'to', 'cc')]))


def meeting_folders(http, start, stop):
    url = BASE + '/drive/v3/files'
    folders = pages(http, url, {
        'q': "name = 'Meet Recordings' and mimeType = 'application/vnd.google-apps.folder' and trashed = false",
        'fields': 'nextPageToken,files(id)', 'pageSize': 100,
    }, 'files')
    for folder in folders:
        params = {
            'q': (f"'{folder['id']}' in parents and mimeType = '{DOC}' and trashed = false "
                  f"and createdTime >= '{start.isoformat()}' and createdTime < '{stop.isoformat()}'"),
            'fields': 'nextPageToken,files(id,name,createdTime)', 'pageSize': 100,
        }
        for doc in pages(http, url, params, 'files'):
            day = datetime.fromisoformat(doc['createdTime']).astimezone(start.tzinfo).date().isoformat()
            yield doc['id'], dict(titulo=doc['name'], data=day, fontes=[], entidades=[])


def meetings(http, start, stop, include_folder=False):
    docs = {}
    params = dict(timeMin=start.isoformat(), timeMax=stop.isoformat(), singleEvents='true',
                  orderBy='startTime', timeZone=start.tzinfo.key, maxResults=250)
    url = BASE + '/calendar/v3/calendars/primary/events'
    for event in pages(http, url, params, 'items'):
        if event.get('status') == 'cancelled':
            continue
        begins = event['start']
        day = begins.get('date')
        if not day:
            day = datetime.fromisoformat(begins['dateTime']).astimezone(start.tzinfo).date().isoformat()
        if not start.date().isoformat() <= day < stop.date().isoformat():
            continue
        organizer = event.get('organizer', {}).get('email', '')
        addresses = [organizer, *(a.get('email', '') for a in event.get('attendees', []))]
        source = 'gcal:' + (event.get('iCalUID') or organizer) + ':' + event['id']
        title = event.get('summary') or 'Compromisso sem título'
        row = dict(id=source, tipo='reuniao', data=day, titulo=title,
                   texto='Compromisso registrado no calendário principal.',
                   origem=event.get('htmlLink') or source, entidades=people(addresses))
        yield row
        for doc in event.get('attachments', []):
            doc_id = doc.get('fileId')
            if not doc_id or doc.get('mimeType') != DOC or not NOTES.search(doc.get('title', '')):
                continue
            item = docs.setdefault(doc_id, dict(titulo=doc['title'], data=day, fontes=[], entidades=[]))
            item['fontes'].append(source)
            item['entidades'].extend(row['entidades'])
    if include_folder:
        for doc_id, metadata in meeting_folders(http, start, stop):
            docs.setdefault(doc_id, metadata)
    for doc_id, metadata in docs.items():
        file_url = BASE + '/drive/v3/files/' + quote(doc_id, safe='') + '/export'
        text = response(http, file_url, {'mimeType': 'text/plain'}).content.decode('utf-8-sig').strip()
        if text:
            yield dict(id=f'gdrive:{doc_id}', tipo='transcricao', texto=text,
                       origem=f'https://docs.google.com/document/d/{doc_id}/edit', **metadata)


def collect(source, first, last, zone, query, include_folder=False):
    if last < first:
        raise ValueError('A data final antecede a inicial.')
    tz = ZoneInfo(zone)
    start = datetime.combine(first, time.min, tz)
    stop = datetime.combine(last + timedelta(days=1), time.min, tz)
    with session(source) as http:
        return list(emails(http, start, stop, query) if source == 'email' else meetings(http, start, stop, include_folder))
