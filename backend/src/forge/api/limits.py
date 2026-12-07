"""Request body size limit for every route (review M3.1 F-08).

FastAPI reads a whole body before any model validation runs, so the limit must act
earlier: a declared ``Content-Length`` above the limit is refused at once, and a body
streamed without a length is counted while it is received. Uploads get their own,
larger limit by path; everything else is JSON and gets 1 MiB.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from starlette.exceptions import HTTPException

from forge.api.errors import problem

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

DEFAULT_BODY_LIMIT = 1024 * 1024
TOO_LARGE = "Richiesta troppo grande"


class _TooLargeError(HTTPException):
    """Raised from ``receive``: FastAPI re-raises HTTPException while reading a body
    (any other exception would become a 400), so the error handler answers 413."""

    def __init__(self) -> None:
        super().__init__(status_code=413, detail=TOO_LARGE)


class BodyLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        default: int = DEFAULT_BODY_LIMIT,
        overrides: tuple[tuple[str, int], ...] = (),
    ) -> None:
        self.app = app
        self.default = default
        self.overrides = tuple((re.compile(pattern), limit) for pattern, limit in overrides)

    def _limit(self, path: str) -> int:
        for pattern, limit in self.overrides:
            if pattern.fullmatch(path):
                return limit
        return self.default

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit(str(scope.get("path", "")))
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None:
            try:
                too_large = int(declared) > limit
            except ValueError:
                too_large = True
            if too_large:
                await problem(413, TOO_LARGE)(scope, receive, send)
                return
        received = 0
        started = False

        async def counting_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _TooLargeError()
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except _TooLargeError:
            if started:  # pragma: no cover - handlers read the body before responding
                raise
            await problem(413, TOO_LARGE)(scope, receive, send)
