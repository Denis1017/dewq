import asyncio
import time

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse


class RequestLimitsMiddleware:
    def __init__(self, app, body_timeout=10):
        self.app = app
        self.body_timeout = body_timeout

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([(b"x-content-type-options", b"nosniff"),
                                (b"x-frame-options", b"DENY"),
                                (b"referrer-policy", b"same-origin")])
                if scope["path"].startswith("/api/"):
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        url_size = len(scope.get("raw_path", b"")) + len(scope.get("query_string", b""))
        headers = scope.get("headers", [])
        if url_size > 4096:
            return await JSONResponse({"detail": "Request URI too long"}, status_code=414)(scope, receive, send_headers)
        if len(headers) > 100 or sum(len(key) + len(value) + 4 for key, value in headers) > 16384:
            return await JSONResponse({"detail": "Request headers too large"}, status_code=431)(scope, receive, send_headers)
        for key, value in headers:
            if key == b"content-length":
                try:
                    length = int(value)
                except ValueError:
                    length = -1
                if length < 0:
                    return await JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)(scope, receive, send_headers)
                if length > 65536:
                    return await JSONResponse({"detail": "Content Too Large"}, status_code=413)(scope, receive, send_headers)

        deadline = time.monotonic() + self.body_timeout

        async def receive_body():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise HTTPException(408, "Request body timeout")
            try:
                return await asyncio.wait_for(receive(), timeout=remaining)
            except TimeoutError:
                raise HTTPException(408, "Request body timeout") from None

        await self.app(scope, receive_body, send_headers)
