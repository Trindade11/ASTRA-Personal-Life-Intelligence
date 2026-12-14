import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from unittest.mock import patch

from astra import email_filters, graph, weekly
from astra.store import connect, save


class FiltrosTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, ASTRA_HOME=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        self.db = connect()
        self.addCleanup(self.db.close)
        self.start = date(2026, 12, 14)
        self.rows = [dict(tipo='email', data=self.start.isoformat(), origem='exemplo',
                          id=str(i), titulo=title, texto=body) for i, (title, body) in enumerate([
            ('Apresentação', 'Podemos tratar da renovação de contrato?'),
            ('RESUMO semanal · edição 42', 'Texto do relatório.'),
            ('Boletim de oportunidades', 'Novas propostas.'),
            ('Re: Boletim de oportunidades', 'Conversa avulsa.'),
            ('Mensagem pessoal', 'Conversamos sobre o resumo semanal.'),
        ])]

    def test_filtros_afetam_busca_e_panorama_antigo(self):
        save(self.db, self.rows)
        self.assertIn('Mensagem pessoal', weekly.overview(self.db, self.start))
        for kind, val in [('tema', 'renovação de contrato'), ('assunto', 'Resumo semanal'),
                          ('titulo', 'BOLETIM de oportunidades')]:
            email_filters.mark(self.db, kind, val)
        email_filters.mark(self.db, 'assunto', 'resumo semanal')
        with closing(connect()) as db:
            rules = email_filters.preferences(db)
            self.assertEqual(len(rules), 3)
            self.assertEqual(email_filters.gmail_query(rules, 'label:piloto'),
                             '{"renovação de contrato" subject:"resumo semanal" subject:"boletim de oportunidades"} (label:piloto)')
            actual = [r['id'] for r in self.rows if email_filters.matches(r, rules)]
            self.assertEqual(actual, ['0', '1', '2'])
            text = weekly.overview(db, self.start)
            self.assertIn('RESUMO semanal', text)
            self.assertNotIn('Re: Boletim', text)
            self.assertNotIn('Mensagem pessoal', text)
            for rule in rules:
                email_filters.unmark(db, rule['id'])
            self.assertEqual(email_filters.preferences(db), [])
            self.assertNotIn('O que chegou por e-mail', weekly.overview(db, self.start))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM registro').fetchone()[0], 5)
            email_filters.mark(db, 'assunto', 'Resumo semanal')
            self.assertEqual(email_filters.preferences(db)[0]['id'], rules[1]['id'])

    def test_sem_regra_interrompe_antes_do_oauth(self):
        with self.assertRaises(ValueError):
            email_filters.gmail_query(None)
        with self.assertRaises(ValueError):
            email_filters.gmail_query([], 'label:piloto')
        self.assertEqual(email_filters.gmail_query(None, 'label:piloto'), 'label:piloto')
        result = subprocess.run([sys.executable, '-m', 'astra', 'coletar', 'email', '--de', '2026-12-14',
                                 '--ate', '2026-12-14'], text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Marque um filtro', result.stderr)

    def test_selecao_no_comando_de_coleta(self):
        from astra.__main__ import main
        email_filters.mark(self.db, 'titulo', 'Boletim de oportunidades')
        argv = ['astra', 'coletar', 'email', '--de', '2026-12-14', '--ate', '2026-12-14']
        with patch.object(sys, 'argv', argv), patch('astra.google_read.collect', return_value=self.rows) as collect:
            main()
        self.assertEqual(collect.call_args.args[4], '{subject:"boletim de oportunidades"}')
        self.assertEqual([r[0] for r in self.db.execute('SELECT id FROM registro')], ['2'])


class AuraTest(unittest.TestCase):
    def test_arquivo_nao_executavel_e_ambiente_tem_precedencia(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'ASTRA_HOME':tmp}, clear=True):
            p = Path(tmp) / 'aura.txt'
            p.write_text('NEO4J_URI=neo4j+s://demo.databases.neo4j.io\nNEO4J_USERNAME=neo4j\nNEO4J_PASSWORD=abc=123\nOTHER=ignored')
            self.assertEqual(graph.connection_settings()['NEO4J_PASSWORD'], 'abc=123')
            self.assertNotIn('OTHER', graph.connection_settings())
            p.write_text(p.read_text().replace('demo.databases.neo4j.io', 'other.example.org'))
            with self.assertRaises(ValueError):
                graph.connection_settings()
            os.environ.update(NEO4J_URI='bolt://127.0.0.1:7687', NEO4J_USERNAME='local', NEO4J_PASSWORD='local')
            self.assertEqual(graph.connection_settings()['NEO4J_USERNAME'], 'local')
