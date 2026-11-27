"""AI providers behind one interface: llm_json(provider, prompt, schema, ...) -> dict.

pick(...) and seo(...) in pick.py are built on top of this, so every provider shares the same prompts,
validation and fallbacks. Hard problems raise PickError (bad key, missing binary); soft ones (timeout, rate limit,
bad JSON) raise LlmSoftError so the caller can fall back to Basic for that call."""
import glob
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

ALL = ["basic", "ollama", "claude_api", "claude_code", "openai", "gemini"]
LLM = {"ollama", "claude_api", "claude_code", "openai", "gemini"}
LABELS = {"basic": "Basic (no AI)", "ollama": "Local (Ollama)", "claude_api": "Claude API",
          "claude_code": "Claude (your Claude plan, no API key)", "openai": "ChatGPT / OpenAI API",
          "gemini": "Google Gemini API"}
DEFAULT_MODELS = {"claude_api": "claude-sonnet-5-5", "claude_code": "sonnet", "openai": "gpt-4.1-mini",
                  "gemini": "gemini-3.5-flash", "ollama": "qwen2.5:7b"}
CLAUDE_CODE_TIMEOUT = 240


def canon(p):
    p = (p or "").strip()
    return {"claude": "claude_api", "heuristic": "basic"}.get(p, p)


def model_key(provider: str) -> str:
    return {"claude_api": "claude_model", "claude_code": "claude_code_model", "openai": "openai_model",
            "gemini": "gemini_model", "ollama": "ollama_model"}[provider]


# ------------------------------------------------------------------ Claude Code CLI
def find_claude_bin():
    """PATH, ~/.claude/local/claude, /opt/homebrew/bin/claude, newest VS Code extension native binary."""
    p = shutil.which("claude")
    if p:
        return p
    home = Path.home()
    for c in (home / ".claude/local/claude", Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude")):
        if c.exists() and os.access(c, os.X_OK):
            return str(c)
    hits = glob.glob(str(home / ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude"))

    def ver(path):
        m = re.search(r"claude-code-(\d+(?:\.\d+)*)", path)
        return tuple(int(x) for x in m.group(1).split(".")) if m else (0,)
    return sorted(hits, key=ver)[-1] if hits else None


def claude_code_version():
    b = find_claude_bin()
    if not b:
        return ""
    try:
        return subprocess.run([b, "--version"], capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:
        return ""


def _clean_env():
    """Never hand API keys to the CLI: it must use the user's own login."""
    drop = {"ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "ANTHROPIC_AUTH_TOKEN"}
    return {k: v for k, v in os.environ.items() if k not in drop}


def extract_json(text: str):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def claude_code_run(prompt: str, schema: dict | None, model: str = "sonnet", timeout: int = CLAUDE_CODE_TIMEOUT,
                    prog=None) -> dict:
    """One `claude -p` call: print mode, JSON output, built-in tools off, no session saved, temp cwd."""
    b = find_claude_bin()
    if not b:
        from .pick import PickError
        raise PickError("Claude Code isn't installed. Install it with: npm install -g @anthropic-ai/claude-code")
    from .pick import LlmSoftError, PickError
    full = prompt
    if schema is not None:
        full += "\n\nReturn ONLY a JSON object that matches this JSON Schema, with no other text:\n" + json.dumps(schema)
    cmd = [b, "-p", full, "--output-format", "json", "--model", model, "--tools", "",
           "--no-session-persistence", "--disable-slash-commands"]
    with tempfile.TemporaryDirectory(prefix="sc_claude_") as cwd:
        t0 = time.time()
        proc = subprocess.Popen(cmd, cwd=cwd, env=_clean_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, stdin=subprocess.DEVNULL)
        stop = threading.Event()
        if prog:
            def tick():
                while not stop.wait(0.4):
                    el = time.time() - t0
                    prog(min(0.95, el / 25.0), f"{int(el)}s elapsed")
            threading.Thread(target=tick, daemon=True).start()
        try:
            out, errtxt = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise LlmSoftError(f"Claude Code timed out after {timeout}s")
        finally:
            stop.set()
    low = (out + errtxt).lower()
    if proc.returncode != 0 or '"is_error":true' in out.replace(" ", ""):
        if any(k in low for k in ("not logged in", "please run /login", "login", "authenticate", "api key")):
            raise PickError("Claude Code isn't signed in. Run `claude` once in Terminal to sign in.")
        if "rate limit" in low or "usage limit" in low or "overloaded" in low:
            raise LlmSoftError("Claude plan usage limit reached: " + (out or errtxt)[-200:])
        raise LlmSoftError("Claude Code failed: " + (errtxt or out)[-300:])
    try:
        data = json.loads(out)
    except Exception:
        raise LlmSoftError("Claude Code returned non-JSON output.")
    if isinstance(data, dict) and data.get("structured_output"):
        return data["structured_output"]
    text = data.get("result", "") if isinstance(data, dict) else ""
    if schema is None:
        return {"text": text}
    try:
        return extract_json(text)
    except Exception:
        raise LlmSoftError("Claude Code returned invalid JSON.")


def claude_code_json(prompt, schema, model="sonnet", prog=None, retries=1):
    from .pick import LlmSoftError
    last = None
    for _ in range(retries + 1):
        try:
            return claude_code_run(prompt, schema, model or "sonnet", prog=prog)
        except LlmSoftError as e:
            last = e
            if "invalid JSON" not in str(e):
                raise
    raise last


# ------------------------------------------------------------------ OpenAI
def openai_json(prompt, schema, model, api_key, max_tokens=1500, timeout=180, prog=None, meter=None):
    from .pick import LlmSoftError, PickError
    if not api_key:
        raise PickError("No OpenAI API key. Add OPENAI_API_KEY in Settings.")
    import openai
    client = openai.OpenAI(api_key=api_key, timeout=timeout)
    text = []
    try:
        stream = client.chat.completions.create(
            model=model, stream=True, max_completion_tokens=max_tokens,
            response_format={"type": "json_schema", "json_schema": {"name": "result", "schema": schema}},
            messages=[{"role": "user", "content": prompt}])
        for ch in stream:
            if ch.choices and ch.choices[0].delta.content:
                piece = ch.choices[0].delta.content
                text.append(piece)
                if meter:
                    meter.add(max(1, len(piece) / 4))
    except openai.AuthenticationError:
        raise PickError("OpenAI rejected the API key. Check it in Settings.")
    except (openai.APITimeoutError, openai.RateLimitError, openai.InternalServerError, openai.APIConnectionError) as e:
        raise LlmSoftError(f"OpenAI: {e}")
    except openai.APIError as e:
        raise PickError(f"OpenAI request failed: {e}")
    try:
        return extract_json("".join(text))
    except Exception:
        raise LlmSoftError("OpenAI returned invalid JSON.")


# ------------------------------------------------------------------ Gemini
def gemini_json(prompt, schema, model, api_key, max_tokens=1500, timeout=180, prog=None, meter=None):
    from .pick import LlmSoftError, PickError
    if not api_key:
        raise PickError("No Gemini API key. Add GEMINI_API_KEY in Settings (free key from Google AI Studio).")
    from google import genai
    from google.genai import errors, types
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout * 1000)))
    # Gemini 2.5+/3.x are thinking models: hidden reasoning tokens count toward max_output_tokens, so a tight
    # limit cuts the JSON off mid-answer. Keep thinking low on 3.x and leave generous headroom for the answer.
    cfg = dict(response_mime_type="application/json", response_json_schema=schema,
               max_output_tokens=max_tokens + 8192)
    if str(model).startswith("gemini-3"):
        cfg["thinking_config"] = types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
    text, finish = [], None
    try:
        for ch in client.models.generate_content_stream(
                model=model, contents=prompt, config=types.GenerateContentConfig(**cfg)):
            for cand in (getattr(ch, "candidates", None) or []):
                if getattr(cand, "finish_reason", None):
                    finish = cand.finish_reason
            if ch.text:
                text.append(ch.text)
                if meter:
                    meter.add(max(1, len(ch.text) / 4))
    except errors.ClientError as e:
        if getattr(e, "code", 0) == 404:
            raise PickError(f"Gemini model '{model}' is not available for this key. Pick another model in Settings.")
        if getattr(e, "code", 0) in (400, 401, 403):
            raise PickError(f"Gemini rejected the request ({e.code}): {str(e)[:200]}")
        raise LlmSoftError(f"Gemini: {e}")
    except errors.APIError as e:
        raise LlmSoftError(f"Gemini: {e}")
    except Exception as e:  # network
        raise LlmSoftError(f"Gemini: {e}")
    raw = "".join(text)
    try:
        return extract_json(raw)
    except Exception:
        why = " (the answer was cut off at the token limit)" if finish and "MAX_TOKENS" in str(finish) else ""
        log.warning("Gemini invalid JSON from %s, finish=%s, %d chars: %r", model, finish, len(raw), raw[-300:])
        raise LlmSoftError(f"Gemini returned invalid JSON{why}.")


# ------------------------------------------------------------------ dispatch
def llm_json(provider: str, prompt: str, schema: dict, cfg: dict, kind="pick", max_tokens=1500, prog=None) -> dict:
    """Shared entry for the providers that go through the generic path (claude_code, openai, gemini)."""
    from . import pick
    from .. import settings
    meter = pick.TokenMeter(kind, max_tokens, prog)
    model = cfg.get(model_key(provider)) or DEFAULT_MODELS[provider]
    if provider == "claude_code":
        out = claude_code_json(prompt, schema, model, prog)
    elif provider == "openai":
        out = openai_json(prompt, schema, model, settings.openai_key(), max_tokens, prog=prog, meter=meter)
    elif provider == "gemini":
        out = gemini_json(prompt, schema, model, settings.gemini_key(), max_tokens, prog=prog, meter=meter)
    else:
        raise ValueError(provider)
    if provider != "claude_code":
        meter.done()
    return out
