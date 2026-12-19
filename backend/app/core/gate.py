"""A limit on how many model requests run at once, shared by every agent (the chat, the Orchestrator's stages, the tasks of a multi-agent run). Ollama keeps one copy of a model in memory and serves
several requests from it, but each extra request costs memory (context) and slows the others; the limit keeps a computer usable. 0 means no limit (the default: nothing changes until a plan sets one)."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager


class InferenceGate:
    def __init__(self) -> None:
        self.limit = 0
        self.active = 0
        self.waiting = 0
        self.peak = 0
        self.served = 0
        self._cond: asyncio.Condition | None = None
        self._loop = None

    def _c(self) -> asyncio.Condition:
        loop = asyncio.get_running_loop()
        if self._cond is None or self._loop is not loop:                       # (one per event loop: tests and the app run their own)
            self._cond, self._loop = asyncio.Condition(), loop
        return self._cond

    def set_limit(self, n: int) -> None:
        self.limit = max(0, min(32, int(n)))
        if self._cond is not None and self._loop is not None and self._loop.is_running():
            async def wake():
                async with self._c():
                    self._c().notify_all()
            self._loop.call_soon_threadsafe(lambda: asyncio.ensure_future(wake()))

    @asynccontextmanager
    async def slot(self):
        c = self._c()
        async with c:
            self.waiting += 1
            try:
                await c.wait_for(lambda: self.limit == 0 or self.active < self.limit)
            finally:
                self.waiting -= 1
            self.active += 1
            self.peak = max(self.peak, self.active)
        try:
            yield
        finally:
            async with c:
                self.active -= 1
                self.served += 1
                c.notify_all()

    def stats(self) -> dict:
        return {"limit": self.limit, "active": self.active, "waiting": self.waiting, "peak": self.peak, "served": self.served}


GATE = InferenceGate()
