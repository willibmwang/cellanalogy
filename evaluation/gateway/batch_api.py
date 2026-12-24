"""Native Batch endpoints only. No redirects, logged credentials, provider text or POST retries."""

from contextlib import closing
from http.client import HTTPSConnection
import json
import re
import secrets

from .adapter import check, encode, request, tls_context

BASE = {"openai": "/v1/batches", "anthropic": "/v1/messages/batches"}
IDENTIFIER = re.compile("[a-zA-Z0-9_-]{1,200}")
DAY = 86400


class ProviderError(Exception):
    def __init__(self, status, obj):
        error = obj.get("error", {})
        if not isinstance(error, dict):
            error = {}
        code = error.get("code") or error.get("type") or ""
        self.code = code if isinstance(code, str) and re.fullmatch("[a-zA-Z0-9_.-]{1,80}", code) else "error"
        self.status = status
        # Never include the message itself. Some validation errors echo inputs.
        message = str(error.get("message", "")).lower()
        self.tags = [word for word in (
            "permission", "scope", "billing", "balance", "credits", "quota",
            "rate limit", "exceeded", "verification", "model", "file", "invalid",
            "organization", "not found", "insufficient", "batch", "token", "version",
            "prepaid", "limit", "access", "too low", "disabled", "api key",
        ) if word in message]
        super().__init__(f"HTTP {status} {self.code} {' '.join(self.tags)}")


class Client:
    def __init__(self, provider, token):
        check(provider in BASE and bool(token))
        self.provider = provider
        self.host, _, self.headers, _ = request(provider, "", 1, "", "", token)
        self.base = BASE[provider]

    def _call(self, path, data=None, content_type="application/json", raw=False):
        check(path.startswith("/v1/"))
        headers = self.headers.copy()
        if data is not None:
            headers["Content-Type"] = content_type
        with closing(HTTPSConnection(self.host, timeout=90, context=tls_context())) as conn:
            conn.request("GET" if data is None else "POST", path, data, headers)
            response = conn.getresponse()
            body = response.read(64 * 1024 * 1024 + 1)
            check(len(body) <= 64 * 1024 * 1024)
            if not 200 <= response.status < 300:
                try:
                    info = json.loads(body)
                except ValueError:
                    info = {}
                raise ProviderError(response.status, info if isinstance(info, dict) else {})
            return body if raw else json.loads(body)

    def models(self):
        suffix = "?limit=1000" if self.provider == "anthropic" else ""
        return {m["id"] for m in self._call("/v1/models" + suffix)["data"]}

    def check_batches(self):
        return "data" in self._call(self.base + "?limit=1")

    def upload(self, lines):
        check(self.provider == "openai")
        boundary = secrets.token_hex(24)
        body = bytearray()
        for name, value in [
            ("purpose", "batch"), ("expires_after[anchor]", "created_at"),
            ("expires_after[seconds]", str(2 * DAY)),
        ]:
            body.extend((f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
                         f'\r\n\r\n{value}\r\n').encode())
        body.extend((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                     'filename="inputs.jsonl"\r\nContent-Type: application/jsonl\r\n\r\n').encode())
        body.extend(lines)
        body.extend(f"\r\n--{boundary}--\r\n".encode())
        result = self._call("/v1/files", bytes(body), "multipart/form-data; boundary=" + boundary)
        check(result["purpose"] == "batch" and IDENTIFIER.fullmatch(result["id"]))
        return result["id"]

    def create(self, payload, file_id=None):
        if self.provider == "openai":
            check(file_id and IDENTIFIER.fullmatch(file_id))
            payload = encode(dict(input_file_id=file_id, endpoint="/v1/responses",
                                  completion_window="24h",
                                  output_expires_after=dict(anchor="created_at", seconds=7 * DAY)))
        else:
            check(file_id is None)
        return self._call(self.base, payload)

    def status(self, batch_id):
        check(IDENTIFIER.fullmatch(batch_id))
        return self._call(f"{self.base}/{batch_id}")

    def results(self, batch):
        if self.provider == "openai":
            paths = []
            for field in ("output_file_id", "error_file_id"):
                file_id = batch.get(field)
                if file_id:
                    check(IDENTIFIER.fullmatch(file_id))
                    paths.append(f"/v1/files/{file_id}/content")
        else:
            check(IDENTIFIER.fullmatch(batch["id"]))
            paths = [self.base + "/" + batch["id"] + "/results"]
        for path in paths:
            for line in self._call(path, raw=True).splitlines():
                if line.strip():
                    yield json.loads(line)
