"""Build and decode Modal Chat Completions locally, without network or credentials."""

import json

from . import adapter


def make_body(repo, packet, *, max_tokens=None):
    """Omit the output limit for provider defaults. Keep the two messages unchanged."""
    system, user = adapter.messages(packet, "predict", allow_donor=True)
    body = {
        "model": repo,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
    }
    if max_tokens is not None:
        adapter.check(type(max_tokens) is int and max_tokens == 4096)
        body["max_tokens"] = max_tokens
    return body


def _tokens(meter, key):
    value = meter.get(key) if isinstance(meter, dict) else None
    return value if type(value) is int and value >= 0 else None


def decode(repo, reply):
    """Retain usage on failures and discard raw content, reasoning and provider metadata."""
    meter = reply.get("usage") if isinstance(reply, dict) else None
    usage = {
        "input_tokens": _tokens(meter, "prompt_tokens"),
        "output_tokens": _tokens(meter, "completion_tokens"),
    }
    try:
        if reply.get("error") is not None:
            return {"error": "errored"}, usage
        if reply["model"] != repo:
            return {"error": "model_mismatch"}, usage
        (choice,) = reply["choices"]
        reason = choice["finish_reason"]
        if reason in ("length", "max_tokens"):
            return {"error": "max_tokens"}, usage
        if reason in ("content_filter", "refusal"):
            return {"error": "refusal"}, usage
        message = choice["message"]
        if message.get("refusal"):
            return {"error": "refusal"}, usage
        adapter.check(reason == "stop" and message.get("role", "assistant") == "assistant")
        adapter.check(not message.get("tool_calls") and not message.get("function_call"))
        prediction = json.loads(message["content"])
        adapter.matrix(prediction, 8)
        # Match evaluation.metrics.validate without importing scipy into the transport.
        adapter.check(all(v <= 2**31 - 1 for row in prediction for v in row))
        return {"prediction": prediction}, usage
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        return {"error": "invalid"}, usage
