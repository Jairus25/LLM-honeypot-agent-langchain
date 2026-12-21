import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from ingress_layer.utils import translator as tr


class Translation(unittest.TestCase):
    def test_native_and_romanized(self):
        from ingress_layer.utils.language_detector import detect_language
        for text, script in [('நன்றி','tam_Taml'),('ধন্যবাদ','ben_Beng'),('नमस्ते','hin_Deva')]:
            self.assertEqual(detect_language(text)['script_tag'],script)
        with patch.dict(os.environ,TRANSLATION_BACKEND='indictrans2',HF_TOKEN=''):
            with self.assertRaisesRegex(tr.TranslationError,'HF_TOKEN'):
                tr.load_indic(tr.INDIC_EN_MODEL_NAME)
            with patch.object(tr,'ollama',return_value='See you tomorrow'):
                self.assertEqual(tr.translate_to_english('naalaiku paakalam','tam_Taml'),'See you tomorrow')

    def test_translation_contract(self):
        def reply(value):
            return io.BytesIO(json.dumps(dict(message=dict(content=json.dumps(dict(translation=value))))).encode())
        with patch.dict(os.environ,TRANSLATION_BACKEND='ollama'), patch.object(tr,'urlopen') as request:
            self.assertEqual(tr.translate_to_english('hello','eng_Latn'),'hello')
            request.assert_not_called()
            request.side_effect=[reply('See you tomorrow'),reply('நாளை சந்திப்போம்'),reply('Bad script'),TimeoutError()]
            self.assertEqual(tr.translate_to_english('நாளை சந்திப்போம்','tam_Taml'),'See you tomorrow')
            self.assertEqual(tr.local_english_to_indic('See you tomorrow','tam_Taml'),'நாளை சந்திப்போம்')
            for _ in range(2):
                with self.assertRaises(tr.TranslationError):
                    tr.local_english_to_indic('See you tomorrow','tam_Taml')


class Reviews(unittest.TestCase):
    def test_account_learning(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,SQLITE_DB_PATH=root+'/test.db'):
            from layer4_agent.app.memory import sqlite_store as store
            from learning import examples, nearest, adapt, install_learning
            with patch.object(store,'DB_PATH',root+'/test.db'):
                store.initialize_db()
                db=store.get_connection()
                db.execute("INSERT INTO web_users VALUES(1,'alice','x','user',''),(2,'bob','x','user','')")
                db.commit()
                db.close()
                text='Can we meet at the library after lunch tomorrow?'
                store.save_turn('tg:1:34',1,'scammer',text,original_text=text)
                store.save_turn('tg:1:34',2,'Margaret','Yes')
                account={'username':'bob','role':'user'}
                app=FastAPI()
                install_learning(app,lambda:account)
                api=TestClient(app)
                labels=dict(language='eng_Latn',verdict='legitimate')
                url='/api/v1/learning/'
                self.assertFalse(examples(1))
                self.assertEqual(api.put(url+'1',json=labels).status_code,404)
                account['username']='alice'
                self.assertEqual(api.put(url+'2',json=labels).status_code,404)
                self.assertEqual(api.put(url+'1',json=labels).status_code,200)
                store.initialize_db()
                rows=examples(1)
                self.assertFalse(examples(2))
                self.assertEqual(nearest(rows,text,'reviewed_language'),'eng_Latn')
                signal={'scam_probability':.5}
                self.assertEqual(adapt(signal,rows,text[:-1]+'.')['scam_probability'],.3)
                self.assertEqual(adapt(signal,rows,'An unrelated message'),signal)
                self.assertEqual(api.put(url+'1',json=dict(language=None,verdict=None)).status_code,200)
                self.assertFalse(examples(1))
