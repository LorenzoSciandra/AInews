"""Motori di scrittura. Gli agenti chiedono sempre un oggetto JSON con uno schema; non hanno strumenti.

- `locale`: llama.cpp con un modello aperto, sullo stesso computer. Nessun costo e nessun testo che esce. Il
  programma parte quando serve e si ferma alla fine, così non occupa memoria fra un giro e l'altro.
- `claude`: l'API di Anthropic. È a pagamento: funziona solo se è accesa anche AINEWS_ASSISTANT.
- `spento`: gli agenti che scrivono non partono; restano selezione e schede a modello fisso.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import secrets
import signal
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
from django.conf import settings

log = logging.getLogger("ainews.agenti")


class EngineUnavailable(Exception):
    """Il motore non c'è, non parte o non risponde in modo leggibile."""


class BadAnswer(EngineUnavailable):
    """Il motore funziona, ma questa risposta non si può usare: si passa alla storia successiva."""


def config() -> dict:
    return settings.AINEWS["AGENTS"]


def status() -> dict:
    """Che cosa può lavorare adesso, senza avviare nulla."""
    cfg = config()
    kind = cfg["engine"]
    if kind == "locale":
        ready = cfg["server"].exists() and cfg["model"].exists()
        reason = (
            f"Modello aperto sul computer ({cfg['model_name']}). Nessun costo."
            if ready
            else "Modello locale non installato: esegui scripts/setup-modello.sh (circa 4 GB)."
        )
        return {"engine": kind, "ready": ready, "reason": reason, "name": cfg["model_name"]}
    if kind == "claude":
        from ..assistant import assistant_status

        st = assistant_status()
        return {
            "engine": kind,
            "ready": st["enabled"],
            "reason": st["reason"],
            "name": st.get("model", "claude"),
        }
    return {"engine": "spento", "ready": False, "reason": "Redazione automatica spenta.", "name": ""}


def _quiet_child() -> None:
    """Il sito e la raccolta vengono prima; e se chi l'ha avviato muore di colpo, il modello non resta orfano."""
    os.nice(15)
    if sys.platform == "linux":
        ctypes.CDLL(None).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG


class LocalEngine:
    """Un processo llama-server privato: ascolta solo su 127.0.0.1 e accetta solo la chiave di questo giro."""

    # Il modello piccolo giudica bene una frase alla volta; quello a pagamento regge l'elenco intero e costa meno così.
    one_by_one = True

    def __init__(self):
        cfg = config()
        self.name = cfg["model_name"]
        self.port, self.cfg = cfg["port"], cfg
        self.key = secrets.token_hex(16)
        self.proc = None

    def start(self) -> None:
        cfg = self.cfg
        if not status()["ready"]:
            raise EngineUnavailable(status()["reason"])
        logs = settings.BASE_DIR / ".runtime/logs"
        logs.mkdir(parents=True, exist_ok=True)
        with (logs / "modello.log").open("ab") as out:
            self.proc = subprocess.Popen(
                [
                    str(cfg["server"]),
                    *("-m", str(cfg["model"]), "--host", "127.0.0.1", "--port", str(self.port)),
                    *("-c", str(cfg["context"]), "-t", str(cfg["threads"]), "-np", "1"),
                    *("-ub", str(cfg.get("ubatch", 64)), "--jinja", "--reasoning-budget", "0", "--no-webui"),
                ],
                stdout=out,
                stderr=out,
                stdin=subprocess.DEVNULL,
                env={**os.environ, "LLAMA_API_KEY": self.key},
                # Resta nel gruppo del processo che lo avvia: «local.sh stop» ferma entrambi.
                preexec_fn=_quiet_child,
            )
        deadline = time.monotonic() + cfg["start_timeout"]
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise EngineUnavailable(
                    "Il modello locale si è chiuso all'avvio: vedi .runtime/logs/modello.log"
                )
            try:
                if httpx.get(f"http://127.0.0.1:{self.port}/health", timeout=2).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(1)
        self.stop()
        raise EngineUnavailable("Il modello locale non è partito in tempo.")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        self.proc = None

    def ask(self, system: str, user: str, schema: dict, *, max_tokens: int = 900) -> dict:
        body = {
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "top_p": 0.9,
            "seed": 7,
            "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "risposta", "strict": True, "schema": schema},
            },
        }
        try:
            res = httpx.post(
                f"http://127.0.0.1:{self.port}/v1/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {self.key}"},
                timeout=self.cfg["ask_timeout"],
                trust_env=False,
            )
            res.raise_for_status()
            choice = res.json()["choices"][0]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise EngineUnavailable(f"Il modello locale non ha risposto: {exc.__class__.__name__}") from exc
        if choice.get("finish_reason") == "length":
            raise BadAnswer("Risposta troppo lunga e interrotta.")
        return read_json(choice["message"].get("content") or "")


class ClaudeEngine:
    """Stessi agenti con l'API di Anthropic. Riusa la chiamata già controllata della redazione assistita."""

    def __init__(self, client=None):
        from ..assistant import AssistantUnavailable, _client, assistant_status

        st = assistant_status()
        if not st["enabled"]:
            raise EngineUnavailable(st["reason"])
        try:
            self.client = client or _client()
        except AssistantUnavailable as exc:
            raise EngineUnavailable(str(exc)) from exc
        self.name = st["model"]

    def start(self) -> None: ...

    def stop(self) -> None: ...

    def ask(self, system: str, user: str, schema: dict, *, max_tokens: int = 900) -> dict:
        from ..assistant import AssistantUnavailable, _call

        try:
            data, _info = _call(self.client, self.name, system, user, schema=_plain(schema))
        except AssistantUnavailable as exc:
            raise EngineUnavailable(str(exc)) from exc
        return data


def _plain(schema):
    """Le uscite strutturate di Claude non accettano limiti su elenchi e numeri: li verifica chi chiama."""
    if isinstance(schema, dict):
        return {
            k: _plain(v) for k, v in schema.items() if k not in {"minItems", "maxItems", "minimum", "maximum"}
        }
    return [_plain(x) for x in schema] if isinstance(schema, list) else schema


def read_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise BadAnswer("Risposta non leggibile.") from exc
    if not isinstance(data, dict):
        raise BadAnswer("Risposta non leggibile.")
    return data


@contextmanager
def open_engine():
    """Motore acceso per la durata di un giro, sempre spento alla fine."""
    st = status()
    if not st["ready"]:
        raise EngineUnavailable(st["reason"])
    engine = LocalEngine() if st["engine"] == "locale" else ClaudeEngine()
    try:
        engine.start()
        yield engine
    finally:
        engine.stop()
