"""Single-worker lifecycle for the Windows edition's Telegram listener."""
import asyncio
import logging
import threading

from layer4_agent.app.orchestrator.persona_manager import PERSONAS

log = logging.getLogger(__name__)


class EngineBusy(Exception):
    pass


class Run:
    def __init__(self, owner, persona):
        self.owner = owner
        self.persona = persona
        self.stop = threading.Event()
        self.ready = threading.Event()


async def supervise(client, run):
    """Only report live after Telegram authenticates the existing session."""
    async def listen():
        await client.connect()
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session authorization expired")
        if not run.stop.is_set():
            run.ready.set()
            await client.run_until_disconnected()

    task = asyncio.create_task(listen())
    try:
        while not run.stop.is_set():
            done, _ = await asyncio.wait([task], timeout=.2)
            if done:
                await task
                break
    finally:
        run.ready.clear()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await client.disconnect()


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.run = None
        self.failed_owner = None

    def status(self, owner):
        with self.lock:
            run = self.run
            persona = None
            if not run:
                state = "failed" if owner == self.failed_owner else "idle"
            elif run.owner != owner:
                state = "busy"
            else:
                persona = run.persona
                state = ("stopping" if run.stop.is_set() else
                         "running" if run.ready.is_set() else "starting")
            return dict(status=state, running=state=="running", persona=persona)

    def start(self, owner, persona, worker, **kwargs):
        with self.lock:
            if self.run:
                raise EngineBusy("An engine is already active. Wait for it to stop.")
            if persona != "auto" and persona not in PERSONAS:
                raise ValueError("Unknown persona")
            run = self.run = Run(owner, persona)
            self.failed_owner = None

            def boot():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    if not run.stop.is_set():
                        worker(interactive=False, owner_id=owner, control=run, **kwargs)
                except Exception:
                    log.exception("Telegram listener failed")
                finally:
                    try:
                        pending = asyncio.all_tasks(loop)
                        for task in pending:
                            task.cancel()
                        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                    finally:
                        loop.close()
                        with self.lock:
                            self.failed_owner = None if run.stop.is_set() else owner
                            self.run = None

            try:
                threading.Thread(target=boot, daemon=True, name="honeypot-engine").start()
            except Exception:
                self.run = None
                raise
            return self.status(owner)

    def switch(self, owner, persona):
        with self.lock:
            if self.status(owner)["status"] != "running":
                raise EngineBusy("Your engine is not running.")
            if persona != "auto" and persona not in PERSONAS:
                raise ValueError("Unknown persona")
            self.run.persona = persona
            return self.status(owner)

    def stop(self, owner):
        with self.lock:
            if self.run:
                if self.run.owner != owner:
                    raise EngineBusy("This engine belongs to another account.")
                self.run.stop.set()
            return self.status(owner)


engine = Engine()
