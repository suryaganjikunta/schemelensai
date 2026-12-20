"""HTTP security headers and request-body size limit middleware."""

from __future__ import annotations

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.responses import error_response


class SecurityHeadersMiddleware:
    """Attach baseline HTTP security headers to all API responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw_headers = list(message.get("headers", []))
                existing_names = {k.lower() for k, _ in raw_headers}
                additions = (
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"x-permitted-cross-domain-policies", b"none"),
                )
                for key, val in additions:
                    if key not in existing_names:
                        raw_headers.append((key, val))
                message = {**message, "headers": raw_headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


class _BodyTooLargeError(Exception):
    pass


class RequestSizeLimitMiddleware:
    """Reject oversized HTTP request bodies cleanly with HTTP 413 JSON envelope."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_body_bytes: int = 65536,
        route_limits: dict[str, int] | None = None,
    ) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.route_limits = dict(route_limits) if route_limits else {}

    def _limit_for_scope(self, scope: Scope) -> int:
        path = scope.get("path", "")
        return self.route_limits.get(path, self.max_body_bytes)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit_bytes = self._limit_for_scope(scope)

        for name, value in scope.get("headers", []):
            if name.lower() == b"content-length":
                try:
                    declared_len = int(value.decode("ascii"))
                except (UnicodeDecodeError, ValueError):
                    declared_len = 0
                if declared_len > limit_bytes:
                    resp = error_response(
                        413,
                        "payload_too_large",
                        f"Request payload exceeds maximum allowed size of {limit_bytes} bytes.",
                    )
                    await resp(scope, receive, send)
                    return
                break

        received_bytes = 0

        async def bounded_receive() -> Message:
            nonlocal received_bytes
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > limit_bytes:
                    raise _BodyTooLargeError()
            return message

        try:
            await self.app(scope, bounded_receive, send)
        except _BodyTooLargeError:
            resp = error_response(
                413,
                "payload_too_large",
                f"Request payload exceeds maximum allowed size of {limit_bytes} bytes.",
            )
            await resp(scope, receive, send)
