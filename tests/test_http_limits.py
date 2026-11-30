import asyncio

from eco.main import ApiBodyLimitMiddleware


def test_chunked_submission_body_is_rejected_before_endpoint_parsing():
    async def scenario():
        messages = [
            {"type": "http.request", "body": b"a" * 8, "more_body": True},
            {"type": "http.request", "body": b"b" * 8, "more_body": False},
        ]
        sent = []

        async def receive():
            return messages.pop(0)

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            while True:
                message = await receive()
                if message["type"] == "http.request" and not message.get("more_body"):
                    break
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        middleware = ApiBodyLimitMiddleware(app, submission_max_bytes=10)
        await middleware(
            {"type": "http", "path": "/api/submissions", "headers": []},
            receive,
            send,
        )
        assert sent[0]["status"] == 413
        assert b"64 KiB" in sent[1]["body"]

    asyncio.run(scenario())


def test_content_length_submission_limit_is_checked_before_reading():
    async def scenario():
        called = False
        sent = []

        async def receive():
            nonlocal called
            called = True
            return {"type": "http.request", "body": b"x" * 11, "more_body": False}

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            raise AssertionError("Oversized requests must not reach the endpoint.")

        middleware = ApiBodyLimitMiddleware(app, submission_max_bytes=10)
        await middleware(
            {
                "type": "http",
                "path": "/api/submissions",
                "headers": [(b"content-length", b"11")],
            },
            receive,
            send,
        )
        assert not called
        assert sent[0]["status"] == 413

    asyncio.run(scenario())


def test_general_api_body_limit_catches_chunked_payloads():
    async def scenario():
        messages = [
            {"type": "http.request", "body": b"a" * 8, "more_body": True},
            {"type": "http.request", "body": b"b" * 8, "more_body": False},
        ]
        sent = []

        async def receive():
            return messages.pop(0)

        async def send(message):
            sent.append(message)

        async def app(scope, receive, send):
            while True:
                message = await receive()
                if message["type"] == "http.request" and not message.get("more_body"):
                    break
            await send({"type": "http.response.start", "status": 200, "headers": []})

        middleware = ApiBodyLimitMiddleware(app, max_bytes=10)
        await middleware(
            {"type": "http", "path": "/api/auth/login", "headers": []},
            receive,
            send,
        )
        assert sent[0]["status"] == 413
        assert b"API request bodies" in sent[1]["body"]

    asyncio.run(scenario())
