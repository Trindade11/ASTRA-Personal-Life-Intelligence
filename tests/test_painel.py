import json
import os
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

from astra import email_filters, web
from astra.store import connect, save


class PainelTest(unittest.TestCase):
    def test_panorama_detalhe_e_filtros(self):
        sample = Path(__file__).resolve().parents[1] / 'exemplos' / 'semana.json'
        start = date(2026, 12, 14)
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, ASTRA_HOME=temp), closing(connect()) as db:
            rows = json.loads(sample.read_text())
            rows[0].update(titulo='Relato A & B', texto='Comparação entre <opções>.')
            save(db, rows)
            card = web.week_page(db, start)
            self.assertIn('6 registros', card)
            self.assertIn('Relato A &amp; B', card)
            self.assertIn(web.record_url(rows[0]['id'], start), card)
            detail = web.record_page(db, 'demo:notas', start)
            self.assertIn('Fontes citadas', detail)
            self.assertIn(web.record_url('demo:agenda', start), detail)
            self.assertIn('&lt;opções&gt;', web.record_page(db, rows[0]['id'], start))
            self.assertIsNone(web.record_page(db, 'inexistente', start))
            email_filters.mark(db, 'titulo', 'Outro boletim')
            self.assertNotIn('Relato A &amp; B', web.week_page(db, start))
            empty = web.week_page(db, date(2027, 1, 4))
            self.assertIn('Ainda não há registros', empty)
            self.assertIn(f'href="/?semana={start}">Ver a última semana com registros', empty)

    def test_navegacao_entre_anos(self):
        start = web.week_start(date(2027, 1, 1))
        self.assertEqual(web.week_label(start), '28 de dezembro de 2026 a 3 de janeiro de 2027')
