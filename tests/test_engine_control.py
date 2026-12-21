import asyncio
import time
import unittest

from engine_control import Engine, EngineBusy, supervise


class FakeClient:
    def __init__(self, authorized=True):
        self.authorized = authorized
        self.closed = False

    async def connect(self):
        await asyncio.sleep(.01)

    async def is_user_authorized(self):
        return self.authorized

    async def run_until_disconnected(self):
        await asyncio.Event().wait()

    async def disconnect(self):
        self.closed = True

    def worker(self, control, **kwargs):
        asyncio.get_event_loop().run_until_complete(supervise(self, control))


class Controls(unittest.TestCase):
    def setUp(self):
        self.engine = Engine()
        self.addCleanup(self.engine.stop, 1)

    def wait(self, expected):
        for _ in range(200):
            if self.engine.status(1)["status"] == expected:
                return
            time.sleep(.01)
        self.fail(str(self.engine.status(1)))

    def test_switch_and_restart(self):
        client = FakeClient()
        self.engine.start(1, "auto", client.worker)
        self.wait("running")
        with self.assertRaises(EngineBusy):
            self.engine.start(1, "Linda", client.worker)
        with self.assertRaises(EngineBusy):
            self.engine.switch(2,"Raj")
        with self.assertRaises(EngineBusy):
            self.engine.stop(2)
        self.assertIsNone(self.engine.status(2)["persona"])
        with self.assertRaises(ValueError):
            self.engine.switch(1,"unknown")
        run = self.engine.run
        self.engine.switch(1, "Chloe")
        self.assertEqual(run.persona,"Chloe")
        self.assertIs(self.engine.run, run)
        self.engine.stop(1)
        self.assertTrue(run.stop.is_set())
        self.wait("idle")
        self.assertTrue(client.closed)
        self.engine.start(1, "Raj", FakeClient().worker)
        self.wait("running")
        self.assertEqual(self.engine.status(1)["persona"],"Raj")
        self.engine.stop(1)
        self.wait("idle")

    def test_stop_starting(self):
        self.engine.start(1, "auto", FakeClient().worker)
        self.engine.stop(1)
        self.wait("idle")
        self.assertFalse(self.engine.status(1)["running"])

    def test_expired(self):
        client = FakeClient(False)
        with self.assertLogs("engine_control", level="ERROR"):
            self.engine.start(1, "auto", client.worker)
            self.wait("failed")
        self.assertTrue(client.closed)
        self.assertFalse(self.engine.status(1)["running"])
