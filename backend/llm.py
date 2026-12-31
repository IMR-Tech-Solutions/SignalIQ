"""The single provider boundary. Only deployment secrets may select a network endpoint."""

import json
import os
from urllib.parse import urlsplit

import urllib3
from psycopg.types.json import Jsonb


class ProviderError(Exception):
    pass


def endpoint(provider):
    if provider == "Claude":
        return "https://api.anthropic.com/v1/messages", os.getenv("ANTHROPIC_API_KEY")
    return os.getenv("OPENAI_BASE_URL", "").rstrip(
        "/"
    ).strip() or "https://api.openai.com/v1", os.getenv("OPENAI_API_KEY")


def configured(provider, task_key=False):
    url, key = endpoint(provider)
    p = urlsplit(url)
    return bool(
        p.hostname
        and not p.username
        and not p.password
        and not p.query
        and not p.fragment
        and (
            p.scheme == "https"
            or (
                p.scheme == "http"
                and p.hostname
                in ("localhost", "127.0.0.1", "host.docker.internal", "ollama")
            )
        )
        and (
            key
            or task_key
            or (
                provider == "OpenAI"
                and p.hostname != "api.openai.com"
                and os.getenv("OPENAI_BASE_URL")
            )
        )
    )


def message(cfg, system, content):
    provider = cfg["provider"]
    base, key = endpoint(provider)
    key = cfg.get("draft_key") or key
    request = {
        "model": cfg["model"],
        "messages": [
            {
                "role": "user",
                "content": json.dumps(content, ensure_ascii=False, default=str),
            }
        ],
    }
    if provider == "Claude":
        request.update(max_tokens=4096, system=system)
        return base, {"x-api-key": key, "anthropic-version": "2023-06-01"}, request
    request["messages"].insert(0, {"role": "system", "content": system})
    return (
        base + "/chat/completions",
        ({"Authorization": "Bearer " + key} if key else {}),
        request,
    )


def send(url, headers, request):
    pool = urllib3.PoolManager()
    try:
        response = pool.request(
            "POST",
            url,
            body=json.dumps(request).encode(),
            headers={"Content-Type": "application/json", **headers},
            redirect=False,
            retries=False,
            timeout=urllib3.Timeout(total=55, connect=6, read=48),
            preload_content=False,
        )
        try:
            if response.status != 200:
                raise ProviderError(f"Provider HTTP {response.status}")
            body = response.read(4_000_001)
            if len(body) > 4_000_000:
                raise ProviderError("Provider response too large")
            return json.loads(body)
        finally:
            response.close()
    finally:
        pool.clear()


def invoke(db, cfg, task, system, content, transport=send):
    url, headers, request = message(cfg, system, content)
    response = None
    cost = inp = out = error = None
    answer = None
    try:
        response = transport(url, headers, request)
        usage = response.get("usage") or {}
        if cfg["provider"] == "Claude":
            inp, out = usage.get("input_tokens"), usage.get("output_tokens")
            text = "".join(
                c["text"] for c in response["content"] if c["type"] == "text"
            )
        else:
            inp, out = usage.get("prompt_tokens"), usage.get("completion_tokens")
            text = response["choices"][0]["message"]["content"]
        if (
            type(inp) is not int
            or type(out) is not int
            or not 0 <= inp <= 1_000_000_000
            or not 0 <= out <= 1_000_000_000
        ):
            inp = out = None
        elif cfg["input_rate"] is not None and cfg["output_rate"] is not None:
            cost = (inp * cfg["input_rate"] + out * cfg["output_rate"]) / 1_000_000
        data = json.loads(
            text.strip()
            .removeprefix("```json")
            .removeprefix("```")
            .removesuffix("```")
            .strip()
        )
        if task.get("purpose") in ("draft", "partner", "studio", "dossier"):
            if not isinstance(data, dict):
                raise ValueError
            answer = data
        else:
            matches = data["matches"]
            if not isinstance(matches, list) or not all(
                isinstance(m, dict)
                and isinstance(m.get("type_id"), str)
                and m["type_id"] in content["types"]
                for m in matches
            ):
                raise ValueError
            answer = matches
    except ProviderError as exc:
        error = str(exc)
    except Exception as exc:
        error = "Invalid response or transport failure (" + type(exc).__name__ + ")"
    table = (
        "tenant.dossier_call"
        if task.get("purpose") == "dossier"
        else "tenant.studio_call"
        if task.get("purpose") == "studio"
        else "tenant.partner_call"
        if task.get("purpose") == "partner"
        else "tenant.draft_call"
        if task.get("purpose") == "draft"
        else "tenant.match_call"
        if task.get("purpose") == "service"
        else "tenant.project_call"
        if task.get("purpose") == "project"
        else "tenant.compatibility_call"
        if task.get("purpose") == "compatibility"
        else "platform.model_call"
    )
    uid = db.execute(
        f"""INSERT INTO {table}(task_id,item_id,provider,model,request,response,problem,input_tokens,output_tokens,cost)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (
            task["id"],
            task["item_id"],
            cfg["provider"],
            (
                response.get("model")
                if isinstance(response, dict) and isinstance(response.get("model"), str)
                else None
            )
            or cfg["model"],
            Jsonb(request),
            Jsonb(response),
            error,
            inp,
            out,
            cost,
        ),
    ).fetchone()["id"]
    if error:
        raise ProviderError(error)
    return answer, uid
