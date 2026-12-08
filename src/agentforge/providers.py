"""Explicit, credential-free model profiles and an opt-in client factory."""

from dataclasses import dataclass
import json
import os
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

from smolagents import OpenAIModel

from .groq_free import CANDIDATES, ENDPOINT, RETRY_POLICY, credential, quota_headers


@dataclass(frozen=True)
class ModelProfile:
    provider: str
    model: str
    endpoint: str
    revision: str | None
    output_parameter: str
    send_seed: bool

    @classmethod
    def resolve(cls, provider: str, model: str, endpoint: str | None, revision: str | None,
                output_parameter: str | None = None, send_seed: bool = True):
        if provider not in {"ollama", "openai", "openai-compatible", "groq"}:
            raise ValueError("Unsupported model provider")
        endpoint = endpoint or {
            "ollama": "http://127.0.0.1:11434/v1", "openai": "https://api.openai.com/v1", "groq": ENDPOINT
        }.get(provider)
        if not endpoint:
            raise ValueError("An OpenAI-compatible provider needs an explicit API base URL")
        parsed = urlsplit(endpoint)
        if (not parsed.hostname or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or not re.fullmatch(r"/(?:[a-zA-Z0-9_.-]+/)*v1/?", parsed.path)
                or any(segment in {".", ".."} for segment in parsed.path.split("/"))):
            raise ValueError("Use a credential-free API base URL ending in /v1")
        if provider == "ollama":
            if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("Ollama must use local loopback HTTP")
            if model.casefold().endswith((":cloud", "-cloud")):
                raise ValueError("Ollama cloud tags require an explicitly approved external provider")
        elif parsed.scheme != "https":
            raise ValueError("External providers require HTTPS")
        if parsed.hostname == "api.groq.com" and provider != "groq":
            raise ValueError("Use the named Groq provider to enforce the Free-plan guard")
        if provider == "groq" and (endpoint.rstrip("/") != ENDPOINT or model not in CANDIDATES):
            raise ValueError("Use the fixed Groq endpoint and a reviewed Free-plan candidate")
        output_parameter = output_parameter or ("max_completion_tokens" if provider in {"openai", "groq"} else "max_tokens")
        if provider == "groq" and output_parameter != "max_completion_tokens":
            raise ValueError("Groq qualification uses max_completion_tokens")
        if output_parameter not in {"max_tokens", "max_completion_tokens"}:
            raise ValueError("Unsupported completion token parameter")
        return cls(provider, model, endpoint.rstrip("/"), revision, output_parameter, send_seed)

    def reasoning_effort(self, profile: str = "legacy") -> str | None:
        if self.provider == "ollama":
            return "none"
        if self.provider == "groq":
            return "none" if self.model == "qwen/qwen3.8-27b" and profile in {"text-code-v2", "text-code-v3", "text-code-v4"} else "low"
        return None

    def metadata(self, *, profile: str = "legacy") -> dict:
        if self.provider != "ollama":
            metadata = {"revision": self.revision, "api_host": urlsplit(self.endpoint).netloc,
                        "endpoint_fingerprint": endpoint_fingerprint(self.endpoint)}
            if self.provider == "groq":
                metadata.update({"plan": "free_attested", "authorized_spend_usd": 0,
                                 "reasoning_effort": self.reasoning_effort(profile), "retry_policy": RETRY_POLICY,
                                 "tool_schema": "task-answer-types-v1"})
            return metadata
        origin = self.endpoint.removesuffix("/v1")
        with urlopen(f"{origin}/api/tags", timeout=3) as response:
            models = json.load(response)["models"]
        match = next((entry for entry in models if entry.get("name") == self.model), None)
        if match is None or match.get("remote_host") or match.get("remote_model"):
            raise ValueError("The model must be installed locally in Ollama")
        with urlopen(f"{origin}/api/version", timeout=3) as response:
            version = json.load(response)["version"]
        digest = match["digest"]
        if self.revision and self.revision != digest:
            raise ValueError("Ollama model digest differs from --model-revision")
        return {"digest": digest, "server_version": version, "details": match.get("details")}

    def client(self, seed: int, *, allow_external: bool = False, profile: str = "legacy") -> tuple[OpenAIModel, str]:
        if self.provider != "ollama" and not allow_external:
            raise ValueError("External inference requires explicit approval and --allow-external")
        if self.provider == "groq":
            key = credential()
        else:
            key = "" if self.provider == "ollama" else os.getenv("AGENTFORGE_API_KEY", "").strip()
        if self.provider == "openai":
            key = key or os.getenv("OPENAI_API_KEY", "").strip()
        if self.provider != "ollama" and not key:
            raise ValueError("Set AGENTFORGE_API_KEY (or OPENAI_API_KEY for OpenAI)")
        if key and any(key in value for value in (self.model, self.endpoint, self.revision or "")):
            raise ValueError("Model configuration contains the API credential")
        effort = self.reasoning_effort(profile)
        options = {"reasoning_effort": effort} if effort is not None else {}
        if self.provider == "groq":
            options.update(extra_body={"service_tier": "on_demand"})
        if self.send_seed:
            options["seed"] = seed
        from openai import DefaultHttpxClient

        last_quota = {}

        def observe_response(response):
            last_quota.clear()
            last_quota.update(quota_headers(response.headers))

        hooks = {"response": [observe_response]} if self.provider == "groq" else None
        transport = DefaultHttpxClient(follow_redirects=False, trust_env=False, event_hooks=hooks)
        try:
            model = OpenAIModel(model_id=self.model, api_base=self.endpoint, api_key=key or "ollama",
                                retry=False, temperature=0,
                                client_kwargs={"max_retries": 0, "http_client": transport}, **options)
        except Exception:
            transport.close()
            raise ValueError("Model client initialization failed") from None
        if self.provider == "groq":
            model.agentforge_retry_policy = RETRY_POLICY
            model.agentforge_typed_answer = True
            model.agentforge_last_quota = last_quota
        return model, key


def endpoint_fingerprint(endpoint: str) -> str:
    from .tasks import digest

    return digest(endpoint.encode())
