import base64
import json
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from astra import google_read as g
from astra.store import connect, records, save
from astra.weekly import overview

EXAMPLE = Path(__file__).resolve().parents[1] / 'exemplos' / 'semana.json'


class PilotTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        env = patch.dict(os.environ, ASTRA_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.db = connect()
        self.addCleanup(self.db.close)
        self.rows = json.loads(EXAMPLE.read_text())

    def test_replay_and_evidence(self):
        self.assertEqual(save(self.db, list(reversed(self.rows))), 6)
        self.assertEqual(save(self.db, self.rows), 0)
        text = overview(self.db, date(2026, 12, 14))
        self.assertIn('O que apareceu na agenda', text)
        self.assertIn('demo:previsao, demo:resultado', text)
        self.assertIn('Ainda não há registros', overview(self.db, date(2027, 1, 1)))
        with self.assertRaises(ValueError):
            save(self.db, [dict(self.rows[3], texto='Previsão editada')])
        self.assertEqual(save(self.db, [dict(self.rows[0], texto='E-mail atualizado')]), 1)

    def test_batch_rollback_and_required_evidence(self):
        with self.assertRaises(ValueError):
            save(self.db, [self.rows[0], dict(self.rows[-1], fontes=['ausente'])])
        self.assertEqual(list(records(self.db)), [])
        with self.assertRaises(ValueError):
            save(self.db, [self.rows[0], dict(self.rows[-1], fontes=[self.rows[0]['id']])])
        self.assertEqual(list(records(self.db)), [])

    def test_google_pages_and_sources(self):
        tz = ZoneInfo('America/Sao_Paulo')
        start = datetime(2026, 12, 14, tzinfo=tz)
        end = datetime(2026, 12, 21, tzinfo=tz)
        plain = base64.urlsafe_b64encode('proposta já enviada'.encode()).decode()
        html = base64.urlsafe_b64encode(b'<p>outra parte</p>').decode()
        msg = {'internalDate': str(int(start.timestamp()*1000)), 'payload': {'mimeType':'multipart/alternative',
               'parts':[{'mimeType':'text/html','body':{'data':html}},
                        {'mimeType':'text/plain','body':{'data':plain}}]}}
        event = {'id':'ev1','iCalUID':'ical1','summary':'Piloto','start':{'date': '2026-12-14'},
                 'attachments':[{'fileId':'doc1','mimeType':g.DOC,'title':'Anotações do Gemini'},
                                {'fileId':'budget','mimeType':g.DOC,'title':'Planilha de preços'}]}
        requests = []
        class Reply:
            ok = True
            content = b'Texto da reuniao'
            def __init__(self, body):
                self.body = body
            def json(self):
                return self.body
        class HTTP:
            def get(self, url, params, timeout):
                requests.append((url, dict(params or {})))
                if url.endswith('/profile'):
                    return Reply({'emailAddress':'owner@example.org'})
                if url.endswith('/messages'):
                    if params.get('pageToken'):
                        return Reply({'messages':[{'id':'m2'}]})
                    return Reply({'messages':[{'id':'m1'}], 'nextPageToken':'2'})
                if '/messages/' in url:
                    return Reply(msg)
                if url.endswith('/events'):
                    return Reply({'items':[event]})
                if url.endswith('/files') and "name = 'Meet Recordings'" in params['q']:
                    return Reply({'files': [{'id': 'folder'}]})
                if url.endswith('/files') and "'folder' in parents" in params['q']:
                    return Reply({'files': [
                        {'id':'doc1','name':'Anotações do Gemini','createdTime':'2026-12-16T16:00:00Z'},
                        {'id':'doc2','name':'Notas avulsas','createdTime':'2026-12-17T01:00:00Z'},
                    ]})
                if url.endswith(('/doc1/export', '/doc2/export')):
                    return Reply({})
                raise AssertionError(url)
        rows = [*g.emails(HTTP(), start, end, 'label:ASTRA'), *g.meetings(HTTP(), start, end, include_folder=True)]
        self.assertEqual(save(self.db, rows), 5)
        self.assertEqual(save(self.db, rows), 0)
        self.assertEqual(rows[0]['texto'], 'proposta já enviada')
        self.assertEqual(rows[3]['fontes'], [rows[2]['id']])
        self.assertEqual(rows[4]['data'], '2026-12-16')
        self.assertEqual(rows[4]['fontes'], [])
        self.assertEqual(sum(url.endswith('/doc1/export') for url, _ in requests), 1)
        self.assertEqual(save(self.db, [dict(rows[3], fontes=[], entidades=[], data='2026-12-16')]), 0)
        self.assertTrue(any(p.get('pageToken') == '2' for _, p in requests))
        self.assertTrue(all('budget' not in url for url, _ in requests))
