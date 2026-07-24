"""Default :class:`ChatProvider` backed by the OpenRouter chat-completions API.

Passes a JSON Schema via ``response_format`` so models that support structured outputs
cannot return non-conforming JSON. The key comes from the caller — never from a flag or
the environment inside this class. Uses only the standard library (``urllib``) so the
package has no hard runtime dependency.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from . import ChatCompletion, ChatRequest


class OpenRouterProvider:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://openrouter.ai/api/v1",
        timeout: float = 60.0,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/") + "/"
        self._timeout = timeout

    def complete(self, request: "ChatRequest") -> "ChatCompletion":
        from . import ChatCompletion  # local import to avoid a package import cycle

        body: dict = {
            "model": request.model,
            "temperature": request.temperature,
            "messages": [
                {"role": m.role.value, "content": m.content} for m in request.messages
            ],
        }

        if request.response_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "jail_config",
                    "strict": True,
                    "schema": request.response_schema,
                },
            }

        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self._base_url + "chat/completions",
            data=data,
            method="POST",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as ex:
            detail = ex.read().decode("utf-8", "replace")
            raise RuntimeError(f"OpenRouter returned {ex.code}: {detail}") from ex

        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as ex:
            raise RuntimeError("No content in OpenRouter response.") from ex

        usage = payload.get("usage") or {}
        return ChatCompletion(
            content=content,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )
