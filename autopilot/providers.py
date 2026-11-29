import asyncio
import ctypes
from ctypes import wintypes
import json
import os
import re
import time
from urllib.parse import quote, urlsplit

import httpx

from .models import Plan


CATALOG = {
    "groq": ("Groq", "compatible", "https://api.groq.com/openai/v1", "fast"),
    "cerebras": ("Cerebras", "compatible", "https://api.cerebras.ai/v1", "fast"),
    "openrouter": ("OpenRouter", "compatible", "https://openrouter.ai/api/v1", "general"),
    "claude": ("Claude", "anthropic", "https://api.anthropic.com/v1", "deep"),
    "openai": ("OpenAI", "compatible", "https://api.openai.com/v1", "deep"),
    "gemini": ("Gemini", "google", "https://generativelanguage.googleapis.com/v1beta", "general"),
    "deepseek": ("DeepSeek", "compatible", "https://api.deepseek.com/v1", "economy"),
    "mistral": ("Mistral", "compatible", "https://api.mistral.ai/v1", "economy"),
    "bedrock": ("Amazon Bedrock", "aws", "", "deep"),
    "ollama": ("Ollama", "local", "http://127.0.0.1:11434/v1", "general"),
    "lmstudio": ("LM Studio", "local", "http://127.0.0.1:1234/v1", "general"),
    "local": ("Local OpenAI-compatible", "local", "http://127.0.0.1:11437/v1", "general"),
}
PREFERENCES = {"turbo": "fast", "deep": "deep", "economy": "economy", "balanced": "general", "auto": "general"}


class ProviderError(ValueError):
    pass


def private_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "http" or not re.fullmatch(r"(?:localhost|127\.0\.0\.1):[0-9]{1,5}", parsed.netloc) or
            parsed.path.rstrip("/") != "/v1" or parsed.query or parsed.fragment or not 1 <= (parsed.port or 0) <= 65535):
        raise ProviderError("Use a loopback HTTP endpoint with a port and /v1.")
    return f"http://127.0.0.1:{parsed.port}/v1"


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def dpapi(data, protect):
    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = Blob(len(data), buffer)
    output = Blob()
    operation = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise ProviderError("Windows could not access the local credential vault.")
    free = ctypes.windll.kernel32.LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        free(output.data)


class Gateway:
    def __init__(self, store):
        self.store = store
        self.ephemeral = {}

    def key(self, identifier):
        if os.name != "nt":
            return self.ephemeral.get(identifier)
        record = self.store.settings(f"credential:{identifier}")
        return dpapi(bytes.fromhex(record), False).decode() if record else None

    def configure(self, identifier, update):
        if identifier not in CATALOG:
            raise ProviderError("Unknown provider.")
        _, kind, endpoint, _ = CATALOG[identifier]
        clean = update.model_dump(exclude={"api_key", "clear_key"})
        if clean["endpoint"] and kind != "local":
            raise ProviderError("Cloud providers use their official endpoint.")
        if clean["model"] and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/@+\- ]{0,299}", clean["model"]):
            raise ProviderError("Use a provider model ID.")
        clean["endpoint"] = private_url(clean["endpoint"] or endpoint) if kind == "local" else ""
        if (update.api_key or update.clear_key) and kind in {"local", "aws"}:
            raise ProviderError("This provider does not use a key from this form.")
        if update.api_key or update.clear_key:
            if os.name == "nt":
                encrypted = dpapi(update.api_key.encode(), True).hex() if update.api_key and not update.clear_key else None
                self.store.put_settings(f"credential:{identifier}", encrypted)
            elif update.clear_key:
                self.ephemeral.pop(identifier, None)
            else:
                self.ephemeral[identifier] = update.api_key
        self.store.put_settings(f"provider:{identifier}", clean)
        self.store.put_settings(f"provider-check:{identifier}", None)
        return self.info(identifier)

    def info(self, identifier):
        name, kind, endpoint, preference = CATALOG[identifier]
        options = self.store.settings(f"provider:{identifier}", {})
        has_key = bool(self.store.settings(f"credential:{identifier}")) if os.name == "nt" else bool(self.ephemeral.get(identifier))
        return {
            "id": identifier, "name": name, "kind": kind, "local": kind == "local",
            "endpoint": options.get("endpoint") or endpoint, "preference": options.get("preference", preference),
            "region": options.get("region", "us-east-1"), "enabled": options.get("enabled", True),
            "model": options.get("model", ""), "has_key": has_key, "check": self.store.settings(f"provider-check:{identifier}"),
            "input_price": options.get("input_price"), "output_price": options.get("output_price"),
        }

    def route(self, provider, profile, use_cloud):
        if provider == "planner":
            return None
        if provider != "auto" and provider not in CATALOG:
            raise ProviderError("Unknown provider.")
        candidates = [self.info(key) for key in CATALOG] if provider == "auto" else [self.info(provider)]
        allowed = []
        for config in candidates:
            if not config["local"] and (profile == "private" or not use_cloud):
                if provider != "auto":
                    raise ProviderError("Enable cloud planning to use this provider.")
                continue
            if config["enabled"] and config["model"] and (config["local"] or config["has_key"] or config["kind"] == "aws"):
                allowed.append(config)
        if not allowed:
            if provider != "auto":
                raise ProviderError("Configure and enable a model in Providers first.")
            return None
        return sorted(allowed, key=lambda item: (item["preference"] != PREFERENCES.get(profile),
                                                not item["local"], not bool(item["check"])))[0]

    async def request(self, config, system=None, prompt=None):
        endpoint, model, kind = config["endpoint"], config["model"], config["kind"]
        key = self.key(config["id"])
        if kind not in {"aws", "local"} and not key:
            raise ProviderError("Save this provider's API key first.")
        if kind == "aws":
            try:
                return await asyncio.wait_for(asyncio.to_thread(self.aws, config, system, prompt), 24)
            except Exception as exc:
                raise ProviderError("Bedrock could not complete the request. Check AWS credentials, region and model access.") from exc
        headers = {}
        if kind == "anthropic":
            headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        elif kind == "google":
            headers["x-goog-api-key"] = key
        elif key:
            headers["Authorization"] = f"Bearer {key}"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(22, connect=4), trust_env=False) as client:
                if prompt is None:
                    response = await client.get(endpoint + "/models", headers=headers)
                elif kind == "anthropic":
                    response = await client.post(endpoint + "/messages", headers=headers, json={
                        "model": model, "max_tokens": 650, "system": system, "messages": [{"role": "user", "content": prompt}],
                    })
                elif kind == "google":
                    name = quote(model.removeprefix("models/"), safe="-_.")
                    response = await client.post(endpoint + f"/models/{name}:generateContent", headers=headers, json={
                        "systemInstruction": {"parts": [{"text": system}]}, "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 850},
                    })
                else:
                    body = {"model": model, "max_tokens": 750, "temperature": 0.1,
                            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
                    if config["id"] == "openai":
                        body["max_completion_tokens"] = body.pop("max_tokens")
                        body.pop("temperature")
                    response = await client.post(endpoint + "/chat/completions", headers=headers, json=body)
                response.raise_for_status()
                result = response.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"{config['name']} returned HTTP {exc.response.status_code}. Check model access and provider limits.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"{config['name']} could not be reached or returned an invalid response.") from exc
        try:
            if prompt is None:
                entries = result.get("models" if kind == "google" else "data", [])
                return [entry["name" if kind == "google" else "id"] for entry in entries][:100]
            if kind == "anthropic":
                usage = result.get("usage", {})
                return "".join(part["text"] for part in result["content"] if part.get("type") == "text"), usage.get("input_tokens"), usage.get("output_tokens")
            if kind == "google":
                usage = result.get("usageMetadata", {})
                return "".join(part.get("text", "") for part in result["candidates"][0]["content"]["parts"] if not part.get("thought")), usage.get("promptTokenCount"), usage.get("candidatesTokenCount")
            usage = result.get("usage", {})
            return result["choices"][0]["message"]["content"], usage.get("prompt_tokens"), usage.get("completion_tokens")
        except (KeyError, TypeError, IndexError) as exc:
            raise ProviderError("The provider returned an incomplete response.") from exc

    @staticmethod
    def aws(config, system, prompt):
        import boto3
        from botocore.config import Config
        settings = Config(connect_timeout=4, read_timeout=18, retries={"total_max_attempts": 1},
                          ignore_configured_endpoint_urls=True)
        session = boto3.Session(region_name=config["region"])
        if prompt is None:
            client = session.client("bedrock", config=settings)
            return [value["modelId"] for value in client.list_foundation_models()["modelSummaries"]][:100]
        client = session.client("bedrock-runtime", config=settings)
        result = client.converse(modelId=config["model"], system=[{"text": system}],
                                 messages=[{"role": "user", "content": [{"text": prompt}]}],
                                 inferenceConfig={"maxTokens": 650, "temperature": 0.1})
        usage = result.get("usage", {})
        return "".join(part.get("text", "") for part in result["output"]["message"]["content"]), usage.get("inputTokens"), usage.get("outputTokens")

    async def check(self, identifier):
        if identifier not in CATALOG:
            raise ProviderError("Unknown provider.")
        config = self.info(identifier)
        start = time.perf_counter()
        try:
            models = await self.request(config)
        except ProviderError:
            self.store.put_settings(f"provider-check:{identifier}", None)
            raise
        result = {"models": models, "latency": round((time.perf_counter() - start) * 1000)}
        self.store.put_settings(f"provider-check:{identifier}", result)
        return result

    async def plan(self, config, prompt):
        guidance = """Return JSON with keys "title" (max 80 chars) and "steps" (array of 1–6).
Each step has "tool" and only documented arguments:
inspect_system (optional int port, local only), inspect_inbox, organize_inbox, clone_repository (repository: public https://github.com/owner/repo),
run_program (exercise: subnet, calculator, or fixture_tests), fill_form (optional name, subject, message, built-in form only),
open_note (title, text), install_package (package: git, python, node, winscp or vscode).
Use only what the user explicitly asks and copy exact names and URLs. No arbitrary commands or scans.
If the request is outside these capabilities return {"unsupported":true}. Output JSON only."""
        start = time.perf_counter()
        raw, incoming, outgoing = await asyncio.wait_for(self.request(config, guidance, prompt), 25)
        try:
            if not isinstance(raw, str):
                raise ValueError
            fence = chr(96) * 3
            raw = raw.strip()
            if raw.startswith(fence):
                raw = re.sub(r"^" + fence + r"(?:json)?\s*|\s*" + fence + r"$", "", raw)
            plan = Plan.model_validate(json.loads(raw))
        except (TypeError, ValueError) as exc:
            raise ProviderError("The model did not return a supported plan.") from exc
        cost = None
        if all(isinstance(value, (int, float)) for value in (incoming, outgoing, config["input_price"], config["output_price"])):
            cost = (incoming * config["input_price"] + outgoing * config["output_price"]) / 1_000_000
        return plan, {"provider": config["id"], "model": config["model"], "input_tokens": incoming, "output_tokens": outgoing,
                      "latency": round((time.perf_counter() - start) * 1000), "cost_usd": cost}
