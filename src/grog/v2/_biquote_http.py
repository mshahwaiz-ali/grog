"""Private, single-request HTTPS worker for the bounded biquote reference probe."""

import http.client
import ssl
import sys

HOST = "biquote.io"
PATH = "/api/XAUUSD?allowStale=false"
MAX_BODY = 16384


def read_tick(timeout_ms):
    """No redirects, proxies, authentication, retries or broker endpoints."""
    if type(timeout_ms) is not int or not 1 <= timeout_ms <= 10000:
        raise ValueError("request timeout")
    connection = http.client.HTTPSConnection(
        HOST, timeout=timeout_ms / 1000, context=ssl.create_default_context(),
    )
    try:
        connection.request("GET", PATH, headers={
            "Accept": "application/json", "Accept-Encoding": "identity",
            "User-Agent": "GROG-reference-probe/1", "Connection": "close",
        })
        with connection.getresponse() as response:
            if response.status != 200:
                raise ValueError(f"HTTP {response.status}")
            content_type = response.getheader("Content-Type", "").split(";")[0].strip().lower()
            if content_type != "application/json":
                raise ValueError("content type")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("content encoding")
            length = response.getheader("Content-Length")
            if length is not None and (
                not length.isascii() or not length.isdecimal()
                or not 1 <= int(length) <= MAX_BODY
            ):
                raise ValueError("content length")
            body = response.read(MAX_BODY + 1)
            if not 1 <= len(body) <= MAX_BODY or (
                length is not None and len(body) != int(length)
            ):
                raise ValueError("response size")
            return body
    finally:
        connection.close()


def main():
    try:
        if len(sys.argv) != 2:
            raise ValueError("request argument")
        body = read_tick(int(sys.argv[1]))
    except (OSError, http.client.HTTPException, ValueError) as exc:
        # No response bodies, credentials or host environment in stderr.
        reason = str(exc)
        if type(exc) is ValueError and reason.startswith("HTTP ") and reason[5:].isdigit():
            print(reason, file=sys.stderr)
        else:
            print("request rejected", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
