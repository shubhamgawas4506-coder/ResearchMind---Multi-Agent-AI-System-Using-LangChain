from starlette.responses import JSONResponse


class BodyLimitMiddleware:

    def __init__(self, app, max_bytes=8_000_000):

        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        if scope.get("method") not in {"POST", "PUT", "PATCH"}:
            return await self.app(scope, receive, send)

        chunks = []
        size = 0
        limit = (
            min(self.max_bytes, 2_125_000)
            if scope.get("path") == "/api/data/profile" else self.max_bytes
        )

        while True:

            message = await receive()

            if message["type"] == "http.disconnect":
                return

            body = message.get("body", b"")
            size += len(body)

            if size > limit:

                response = JSONResponse(
                    {"detail": "Request body too large"},
                    status_code=413
                )

                return await response(scope, receive, send)

            chunks.append(body)

            if not message.get("more_body", False):
                break

        body = b"".join(chunks)
        delivered = False

        async def replay():

            nonlocal delivered

            if not delivered:

                delivered = True

                return {
                    "type": "http.request",
                    "body": body,
                    "more_body": False
                }

            return await receive()

        return await self.app(scope, replay, send)
