"""Bound expensive public operations in the single-worker demo."""
from collections import OrderedDict, deque
from time import monotonic

from starlette.responses import JSONResponse


class DemoLimits:
    limits = {"/api/eval/token": 90, "/api/auth/login": 30, "/api/auth/signup": 30,
              "/api/voice/transcribe": 15, "/api/chat": 120, "/api/chat/stream": 120}

    def __init__(self, app):
        self.app = app
        self.windows = OrderedDict()

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").rstrip("/")
        if scope.get("method") == "POST" and path in self.limits:
            key = ((scope.get("client") or ("unknown",))[0], path)
            window = self.windows.setdefault(key, deque())
            self.windows.move_to_end(key)
            if len(self.windows) > 4096:
                self.windows.popitem(last=False)
            now = monotonic()
            while window and window[0] <= now - 60:
                window.popleft()
            if len(window) >= self.limits[path]:
                return await JSONResponse({"detail": "Too many requests"}, 429,
                                          headers={"Retry-After": "60"})(scope, receive, send)
            window.append(now)
        await self.app(scope, receive, send)
