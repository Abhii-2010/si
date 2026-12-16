"""Multi-provider AI abstraction with real-time token streaming and zero leaked thinking text."""

from __future__ import annotations

import contextlib
import inspect
import json
import re
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Iterator, get_type_hints

from google import genai
from google.genai import types

from si_core import resources


@dataclass
class ProviderResponse:
    text: str
    tool_calls: list[dict[str, Any]]
    raw_assistant_message: Any
    provider: str
    model: str
    latency_ms: int = 0
    ttft_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


def _py_type_to_json_schema(ann: Any) -> str:
    s = str(ann).lower()
    if "int" in s:
        return "integer"
    if "float" in s:
        return "number"
    if "bool" in s:
        return "boolean"
    return "string"


def python_tool_to_openai_schema(fn: Callable[..., Any]) -> dict[str, Any]:
    sig = inspect.signature(fn)
    try:
        hints = get_type_hints(fn)
    except Exception:
        hints = {}
    doc = inspect.getdoc(fn) or fn.__name__
    first_line = doc.splitlines()[0].strip()

    properties: dict[str, Any] = {}
    required: list[str] = []
    for name, param in sig.parameters.items():
        ptype = _py_type_to_json_schema(hints.get(name, str))
        properties[name] = {"type": ptype, "description": name.replace("_", " ")}
        if param.default is inspect.Parameter.empty:
            required.append(name)

    return {
        "type": "function",
        "function": {
            "name": fn.__name__,
            "description": first_line[:240],
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


def _strip_think_tags(text: str) -> str:
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", text or "", flags=re.IGNORECASE)
    cleaned = re.sub(r"<think>[\s\S]*$", "", cleaned, flags=re.IGNORECASE)
    return cleaned.strip()


class OpenAICompatibleProvider:
    """Supports Ollama (/v1) and any OpenAI-compatible API endpoint with real-time token streaming."""

    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str = "ollama",
        timeout_sec: float = 65.0,
        is_ollama: bool = True,
    ) -> None:
        self.name = name
        self.base_url = base_url.strip().rstrip("/")
        self.api_key = api_key or "ollama"
        self.timeout_sec = timeout_sec
        self.is_ollama = is_ollama

    def _build_payload(
        self,
        model: str,
        system_instruction: str,
        messages: list[dict[str, Any]],
        tools: list[Callable[..., Any]] | None,
        max_tokens: int,
        stream: bool,
    ) -> dict[str, Any]:
        sys_text = system_instruction
        if self.is_ollama and "qwen3" in model.lower():
            sys_text = "/no_think\n" + sys_text

        oai_messages: list[dict[str, Any]] = [{"role": "system", "content": sys_text}]
        oai_messages.extend(messages)

        payload: dict[str, Any] = {
            "model": model,
            "messages": oai_messages,
            "stream": stream,
            "temperature": 0.3,
            "max_tokens": max_tokens,
        }
        if self.is_ollama:
            payload["keep_alive"] = "15m"
            payload["reasoning_effort"] = "none"
        if tools:
            payload["tools"] = [python_tool_to_openai_schema(fn) for fn in tools]
        return payload

    def generate(
        self,
        model: str,
        system_instruction: str,
        messages: list[dict[str, Any]],
        tools: list[Callable[..., Any]] | None = None,
        max_tokens: int = 320,
    ) -> ProviderResponse:
        final: ProviderResponse | None = None
        for ev in self.generate_stream(model, system_instruction, messages, tools=tools, max_tokens=max_tokens):
            if ev["type"] == "response":
                final = ev["resp"]
        assert final is not None
        return final

    def generate_stream(
        self,
        model: str,
        system_instruction: str,
        messages: list[dict[str, Any]],
        tools: list[Callable[..., Any]] | None = None,
        max_tokens: int = 320,
    ) -> Iterator[dict[str, Any]]:
        payload = self._build_payload(model, system_instruction, messages, tools, max_tokens, stream=True)
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )

        text_parts: list[str] = []
        tc_acc: dict[int, dict[str, str]] = {}
        in_think_block = False
        pending_buf = ""
        t0 = time.perf_counter()
        ttft_ms: int | None = None
        input_tokens: int | None = None
        output_tokens: int | None = None

        slot_provider = "ollama" if self.is_ollama else self.name
        with contextlib.ExitStack() as stack:
            stack.enter_context(resources.acquire_provider_slot(slot_provider, timeout_sec=self.timeout_sec))
            resp = stack.enter_context(urllib.request.urlopen(req, timeout=self.timeout_sec))
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                usage = chunk.get("usage")
                if isinstance(usage, dict):
                    pt = usage.get("prompt_tokens")
                    ct = usage.get("completion_tokens")
                    if isinstance(pt, int):
                        input_tokens = pt
                    if isinstance(ct, int):
                        output_tokens = ct
                elif isinstance(chunk.get("prompt_eval_count"), int) or isinstance(chunk.get("eval_count"), int):
                    if isinstance(chunk.get("prompt_eval_count"), int):
                        input_tokens = int(chunk["prompt_eval_count"])
                    if isinstance(chunk.get("eval_count"), int):
                        output_tokens = int(chunk["eval_count"])

                choice = (chunk.get("choices") or [{}])[0]
                delta = choice.get("delta") or {}

                # Accumulate tool calls
                for tc in delta.get("tool_calls") or []:
                    if ttft_ms is None:
                        ttft_ms = int((time.perf_counter() - t0) * 1000)
                    idx = int(tc.get("index", 0))
                    slot = tc_acc.setdefault(idx, {"id": tc.get("id") or f"call_{idx}", "name": "", "arguments": ""})
                    if tc.get("id"):
                        slot["id"] = tc["id"]
                    fn_obj = tc.get("function") or {}
                    if fn_obj.get("name"):
                        slot["name"] += fn_obj["name"]
                    if fn_obj.get("arguments"):
                        slot["arguments"] += fn_obj["arguments"]

                # Stream visible text while suppressing any <think>...</think> blocks
                piece = delta.get("content") or ""
                if piece and not tc_acc:
                    pending_buf += piece
                    while pending_buf:
                        if in_think_block:
                            end_idx = pending_buf.lower().find("</think>")
                            if end_idx == -1:
                                if len(pending_buf) > 16:
                                    pending_buf = pending_buf[-16:]
                                break
                            pending_buf = pending_buf[end_idx + 8 :]
                            in_think_block = False
                        else:
                            start_idx = pending_buf.lower().find("<think>")
                            if start_idx != -1:
                                before = pending_buf[:start_idx]
                                if before:
                                    if ttft_ms is None:
                                        ttft_ms = int((time.perf_counter() - t0) * 1000)
                                    text_parts.append(before)
                                    yield {"type": "delta", "text": before}
                                pending_buf = pending_buf[start_idx + 7 :]
                                in_think_block = True
                            else:
                                # Hold back up to 7 chars in case '<think>' splits across chunks
                                if len(pending_buf) > 7 and "<" in pending_buf[-7:]:
                                    safe_cut = pending_buf.rfind("<")
                                    emit = pending_buf[:safe_cut]
                                    pending_buf = pending_buf[safe_cut:]
                                else:
                                    emit = pending_buf
                                    pending_buf = ""
                                if emit:
                                    if ttft_ms is None:
                                        ttft_ms = int((time.perf_counter() - t0) * 1000)
                                    text_parts.append(emit)
                                    yield {"type": "delta", "text": emit}
                                break

        if pending_buf and not in_think_block and not tc_acc:
            clean_tail = _strip_think_tags(pending_buf)
            if clean_tail:
                if ttft_ms is None:
                    ttft_ms = int((time.perf_counter() - t0) * 1000)
                text_parts.append(clean_tail)
                yield {"type": "delta", "text": clean_tail}

        parsed_calls: list[dict[str, Any]] = []
        raw_tc_list: list[dict[str, Any]] = []
        for idx in sorted(tc_acc):
            slot = tc_acc[idx]
            try:
                args_dict = json.loads(slot["arguments"]) if slot["arguments"].strip() else {}
            except json.JSONDecodeError:
                args_dict = {}
            parsed_calls.append({"id": slot["id"], "name": slot["name"], "args": args_dict})
            raw_tc_list.append(
                {
                    "id": slot["id"],
                    "type": "function",
                    "function": {"name": slot["name"], "arguments": slot["arguments"] or "{}"},
                }
            )

        full_text = _strip_think_tags("".join(text_parts))
        raw_msg: dict[str, Any] = {"role": "assistant", "content": full_text}
        if raw_tc_list:
            raw_msg["tool_calls"] = raw_tc_list

        latency_ms = int((time.perf_counter() - t0) * 1000)
        yield {
            "type": "response",
            "resp": ProviderResponse(
                text=full_text,
                tool_calls=parsed_calls,
                raw_assistant_message=raw_msg,
                provider=self.name,
                model=model,
                latency_ms=latency_ms,
                ttft_ms=ttft_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            ),
        }


class GeminiProvider:
    """Official Google GenAI Gemini provider with real-time token streaming."""

    name = "gemini"

    def __init__(self, api_key: str, timeout_ms: int = 12000) -> None:
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def generate_stream(
        self,
        model: str,
        system_instruction: str,
        contents: list[types.Content],
        tools: list[Callable[..., Any]] | None = None,
        max_tokens: int = 1200,
    ) -> Iterator[dict[str, Any]]:
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=tools or None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True) if tools else None,
            temperature=0.35,
            max_output_tokens=max_tokens,
        )

        text_parts: list[str] = []
        parsed_calls: list[dict[str, Any]] = []
        raw_content: Any = None
        t0 = time.perf_counter()
        ttft_ms: int | None = None
        input_tokens: int | None = None
        output_tokens: int | None = None

        with resources.acquire_provider_slot("gemini", timeout_sec=18.0):
            stream_resp = self.client.models.generate_content_stream(
                model=model,
                contents=contents,
                config=config,
            )
            for ch in stream_resp:
                um = getattr(ch, "usage_metadata", None)
                if um is not None:
                    pt = getattr(um, "prompt_token_count", None)
                    ct = getattr(um, "candidates_token_count", None)
                    if isinstance(pt, int):
                        input_tokens = pt
                    if isinstance(ct, int):
                        output_tokens = ct

                fcs = getattr(ch, "function_calls", None) or []
                if fcs:
                    if ttft_ms is None:
                        ttft_ms = int((time.perf_counter() - t0) * 1000)
                    for idx, fc in enumerate(fcs):
                        parsed_calls.append(
                            {
                                "id": getattr(fc, "id", None) or f"gcall_{len(parsed_calls) + idx}",
                                "name": fc.name,
                                "args": dict(fc.args or {}),
                            }
                        )
                    if getattr(ch, "candidates", None):
                        raw_content = ch.candidates[0].content
                    continue

                piece = getattr(ch, "text", None)
                if piece and not parsed_calls:
                    if ttft_ms is None:
                        ttft_ms = int((time.perf_counter() - t0) * 1000)
                    text_parts.append(piece)
                    yield {"type": "delta", "text": piece}

                if getattr(ch, "candidates", None) and raw_content is None:
                    raw_content = ch.candidates[0].content

        full_text = "".join(text_parts).strip() if not parsed_calls else ""
        latency_ms = int((time.perf_counter() - t0) * 1000)
        yield {
            "type": "response",
            "resp": ProviderResponse(
                text=full_text,
                tool_calls=parsed_calls,
                raw_assistant_message=raw_content,
                provider="gemini",
                model=model,
                latency_ms=latency_ms,
                ttft_ms=ttft_ms,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            ),
        }
