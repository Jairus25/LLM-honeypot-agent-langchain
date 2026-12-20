"""Run in a separate process with python -m unittest discover -s tests."""
import json
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI, Header
from fastapi.testclient import TestClient

temp = tempfile.TemporaryDirectory()
os.environ['SQLITE_DB_PATH'] = temp.name + '/test.db'
from layer4_agent.app.memory import sqlite_store as store
from layer6_threat_intelligence import analyzer
import report_archive as archive

with patch.dict(sys.modules, spacy=SimpleNamespace(load=lambda _: lambda text: SimpleNamespace(ents=[]))):
    from layer5_intelligence import extractor
sys.modules["layer5_intelligence.extractor"] = extractor


def current(account: str = Header("alice")):
    return {"username": account, "role": "developer" if account == "dev" else "user"}


def client():
    app = FastAPI()
    archive.install_reports(app, current)
    return TestClient(app)


class Reports(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        store.DB_PATH = folder.name + '/local.db'
        store.initialize_db()
        with archive.transaction() as db:
            db.execute("INSERT INTO web_users VALUES(1,'alice','x','user',''),(2,'dev','x','developer','')")
            db.execute("INSERT INTO user_telegram_configs VALUES(1,1,1,'x','x',1)")
            legacy = dict(session_id='123', raw_conversation=[dict(sender="scammer", message="Urgent bank notice")],
                          entities={"urls":["https://example.invalid"]}, tactics=["urgency"], final_p_scam=.89,
                          confidence_note="rule-based", agent_persona_used="Margaret", conversation_turns=1)
            db.execute("INSERT INTO intelligence_reports VALUES(1,'123',?,'2026-01-01T00:00:00')",(json.dumps(legacy),))
        store.save_turn('123',1,'scammer','Urgent bank notice')

    def second_account(self):
        with archive.transaction() as db:
            db.execute("INSERT INTO web_users VALUES(3,'bob','x','user','')")

    def test_ambiguous(self):
        self.second_account()
        self.assertEqual(client().get('/api/v1/reports').json(),[])
        self.assertIsNotNone(store.get_report('123'))

    def test_archive(self):
        api = client()
        url = '/api/v1/reports'
        self.assertEqual(api.get(url+'/1').json()['state'],'legacy')
        self.assertEqual(len(store.get_conversation('tg:1:123')),1)
        self.second_account()
        self.assertEqual(api.get(url, headers={'account':'dev'}).status_code,403)
        self.assertEqual(api.get(url, headers={'account':'bob'}).json(),[])
        self.assertEqual(api.get(url+'/1', headers={'account':'bob'}).status_code,404)
        self.assertEqual(api.post(url+'/1/reanalyze', headers={'account':'bob'}).status_code,404)
        with patch.object(extractor,'generate',return_value=dict(scam_type='phishing', confidence_note='Suspicious request', additional_tactics=[])), patch.object(analyzer,'generate',return_value=dict(summary="Urgency",recommendation="Verify directly")):
            self.assertEqual(api.post(url+'/1/reanalyze').json(),{'id':2})
        r = client().get(url+'/2').json()
        self.assertEqual((r['mode'],r['threat']['mode']),('ai','ai'))
        self.assertEqual(r['threat']['action'],'Verify directly')
        self.assertFalse('example.invalid' in str(r) or 'raw_conversation' in r)
        self.assertEqual(api.get(url+'/1').json()['state'],'legacy')
        key = 'tg:1:987'
        store.save_turn(key,1,'scammer','Urgent bank notice https://example.invalid')
        with patch.object(extractor,'generate',side_effect=TimeoutError), patch.object(analyzer,'generate',side_effect=TimeoutError):
            report = extractor.run_extraction(key,.9)
            self.assertEqual(api.post(url+'/1/reanalyze').status_code,409)
            archive.analyze(report.pop('_version'),report)
        r=api.get(url+'/3').json()
        self.assertEqual((r['mode'],r['threat']['mode']),('rules','rules'))
        self.assertEqual(r['threat']['linked'],1)
        self.assertNotIn('example.invalid',str(r))
        store.save_report(key,report)
        rows=client().get(url).json()
        self.assertEqual(len(rows),4)
        self.assertEqual(rows[0]['state'],'interrupted')
