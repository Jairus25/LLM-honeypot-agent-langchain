"""Integration tests with synthetic private messages. Run after training both models."""
import asyncio
import threading
import os
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient


class TelegramHistory(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db = str(Path(folder.name) / "history.db")
        self.enterContext(patch.dict(os.environ, SQLITE_DB_PATH=db,
                                    JWT_SECRET_KEY="integration-test-only-" * 3,
                                    CREDENTIAL_ENCRYPTION_KEY=Fernet.generate_key().decode()))
        from layer4_agent.app.memory import sqlite_store as store
        self.enterContext(patch.object(store, "DB_PATH", db))
        store.initialize_db()
        sys.path.insert(0, str(Path(__file__).parent / "layer7-dashboard"))
        self.addCleanup(sys.path.pop, 0)
        import app
        import decision_gate.router as router
        import ingress_layer.app as ingress
        self.ingress = ingress
        self.router = router
        self.enterContext(patch.object(app, "DB_PATH", db))
        app.init_db()
        router.initialize_archive()  # Each test uses a fresh database, even after app import.
        self.api = TestClient(app.app)
        self.api.headers["Authorization"] = "Bearer " + app.create_access_token("tester", "user")
        self.store = store
        with store.get_connection() as conn:
            conn.execute("INSERT INTO web_users VALUES(1,'tester','unused','user','')")
        client = AsyncMock()
        client.on = MagicMock()
        client.action = MagicMock()
        client.on.return_value = lambda handler: setattr(self, "handler", handler)
        client.action.return_value = nullcontext()
        with patch.object(ingress, "TelegramClient", return_value=client) as factory:
            router.run_honeypot_system(False, 1, "dummy", owner_id=1)
        self.assertFalse(factory.call_args.kwargs["sequential_updates"])
        self.event = SimpleNamespace(raw_text="Test notice", sender=None, sender_id=7001,
                                     chat_id=7001, is_reply=False, reply=AsyncMock(),
                                     get_input_chat=AsyncMock(return_value=None))
        self.enterContext(patch.object(ingress, "detect_language", return_value={
            "prediction":"eng_Latn", "script_tag":"eng_Latn"}))

    def history(self):
        response = self.api.get("/api/v1/history/tester")
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_suppressed_incoming_only(self):
        self.store.save_turn("tg:1:7001", 1, "Raj", "[Ingress Log]: Monitoring")
        self.store.save_turn("tg:11:7001", 1, "scammer", "Another account")
        with patch.object(self.ingress, "run_layer2_engine", return_value={
                "scam_probability":.5464, "manipulation_strategy":"urgent"}):
            await self.handler(self.event)
        self.event.reply.assert_not_awaited()
        self.assertEqual([t["message"] for t in self.history()], ["Test notice"])
        self.assertEqual(self.history()[0]["scam_probability"], .5464)
        self.assertEqual(self.api.get("/api/v1/history/another").status_code, 403)

    async def test_first_turn_secret_request(self):
        self.event.raw_text = "Hi sir urgently give ur bank ATM PIN, for safety purpose"
        with patch.object(self.ingress, "run_layer2_engine", return_value={
                "scam_probability":.4423, "manipulation_strategy":"urgent"}):
            await self.handler(self.event)
        self.event.reply.assert_awaited_once()
        rows = self.history()
        self.assertEqual(rows[0]["scam_probability"], .4423)
        self.assertIn("check directly with my bank", rows[1]["message"])
        self.assertEqual(self.event.reply.await_args.args[0],rows[1]["message"])

        self.assertEqual(len(self.api.get("/api/v1/reports").json()), 1)

    async def test_local_models_with_abbreviated_request(self):
        from ingress_layer.utils.language_detector import detect_language
        self.event.raw_text = "hi sir gimme ur bank atm pin, urgently we are from hdfs bank real authority saarrr"
        with patch.object(self.ingress, "detect_language", detect_language), \
             patch.object(self.ingress, "translate_to_english", side_effect=TimeoutError):
            await self.handler(self.event)
        self.event.reply.assert_awaited_once()
        rows = self.history()
        self.assertIsNotNone(rows[0]["scam_probability"])
        self.assertEqual(rows[1]["message"], self.event.reply.await_args.args[0])
        reports = self.api.get("/api/v1/reports").json()
        self.assertEqual([report["state"] for report in reports], ["complete"])

    async def test_burst_and_failed_delivery(self):
        started, release = threading.Event(), threading.Event()

        def slow_translation(text, script):
            started.set()
            release.wait(10)
            return text

        with patch.object(self.ingress, "translate_to_english", side_effect=slow_translation), \
             patch.object(self.ingress, "run_layer2_engine", return_value={
                 "scam_probability": .21, "manipulation_strategy": "urgent"}):
            first = asyncio.create_task(self.handler(self.event))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 3))
                target = SimpleNamespace(**vars(self.event))
                target.raw_text = "hi sir gimme ur bank atm pin, urgently we are from hdfs bank real authority saarrr"
                target.reply = AsyncMock(side_effect=RuntimeError("offline"))
                with self.assertRaisesRegex(RuntimeError, "offline"):
                    await asyncio.wait_for(self.handler(target), 5)
                self.assertFalse(first.done())
                rows = self.history()
                self.assertEqual([r["message"] for r in rows], ["Test notice", target.raw_text])
                self.assertEqual(rows[0]["detected_language"], "pending")
                reports = self.api.get("/api/v1/reports").json()
                self.assertEqual(len(reports), 1)
                detail = self.api.get(f"/api/v1/reports/{reports[0]['id']}").json()
                self.assertEqual(detail["state"], "complete")
                self.assertEqual(detail["probability"], .21)
                self.assertEqual(detail["turns"], 1)
                self.assertEqual(detail["timeline"]["hook"], target.raw_text)
                self.assertEqual(detail["threat"]["severity"], "HIGH")
                self.assertEqual(detail["mode"], "rules")
            finally:
                release.set()
                await first

    async def test_tanglish_scoring(self):
        self.event.raw_text = "naalaiku class irukka"
        def signals(text):
            return dict(scam_probability=.2 if text == self.event.raw_text else .4,
                        manipulation_strategy="neutral")
        with patch.object(self.ingress, "detect_language", return_value={
                "prediction": "tanglish", "script_tag": "tam_Taml"}), \
             patch.object(self.ingress, "run_layer2_engine", side_effect=signals), \
             patch.object(self.ingress, "translate_to_english", side_effect=["Class tomorrow?", TimeoutError()]):
            await self.handler(self.event)
            await self.handler(self.event)
        first, second = self.history()
        self.assertAlmostEqual(first["scam_probability"], .27)
        self.assertAlmostEqual(second["scam_probability"], .2)
        self.assertIn("translation failed", second["detected_language"])
        self.event.reply.assert_not_awaited()

    async def test_failed_processing_preserves_original(self):
        with patch.object(self.ingress, "translate_to_english", side_effect=TimeoutError):
            await self.handler(self.event)
        with patch.object(self.ingress, "run_layer2_engine", side_effect=ValueError):
            await self.handler(self.event)
        rows = self.history()
        self.assertEqual(len(rows),2)
        self.assertTrue(all(t['original_text']=="Test notice" and t['scam_probability'] is None for t in rows))
        self.event.reply.assert_not_awaited()

    async def test_only_accepted_replies_are_saved(self):
        self.event.reply.side_effect = [RuntimeError("send failed"), None]
        with patch.object(self.ingress, "run_layer2_engine", return_value={
                "scam_probability":.9,"manipulation_strategy":"urgent"}), \
             patch.object(self.router, "execute_layer4_cascade", return_value="English draft"), \
             patch.object(self.ingress, "local_english_to_indic", return_value="Sent version"):
            with self.assertRaises(RuntimeError):
                await self.handler(self.event)
            self.assertEqual(len(self.history()),1)
            await self.handler(self.event)
        self.assertEqual([r["message"] for r in self.history()], ["Test notice","Test notice","Sent version"])


if __name__ == "__main__":
    unittest.main()
