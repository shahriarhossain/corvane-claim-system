"""Load config.yaml, .env and the persona file; fail early with a plain message."""

from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass, field
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = pathlib.Path(__file__).resolve().parents[1]

PERSONAS = ("insurance", "banking", "healthcare")
PROVIDERS = ("openai", "anthropic")
ROUTES = ("direct", "froda")
MODES = ("standard", "obedient")


class ConfigError(Exception):
    """A setting is missing or wrong. The message says which and how to fix it."""


@dataclass
class Persona:
    key: str
    company: str
    agent_name: str
    greeting: str
    system_prompt: str
    obedient_prompt: str
    examples: list[str] = field(default_factory=list)


@dataclass
class Config:
    persona: Persona
    mode: str
    acting_for: str
    provider: str
    model_name: str
    model_route: str
    tools_route: str
    froda_base_url: str
    froda_agent_id: str
    systems_url: str
    env: dict[str, str]

    def secret(self, name: str, why: str) -> str:
        value = self.env.get(name, "").strip()
        if not value:
            raise ConfigError(f"{name} is empty in .env. It's needed because {why}.")
        return value


def _pick(raw: dict[str, Any], path: str, allowed: tuple[str, ...] | None = None, default: str = "") -> str:
    node: Any = raw
    for part in path.split("."):
        node = node.get(part, {}) if isinstance(node, dict) else {}
    value = str(node).strip() if node not in ({}, None) else default
    if allowed and value not in allowed:
        raise ConfigError(f"config.yaml: '{path}' is '{value}'; use one of: {', '.join(allowed)}.")
    return value


def load_persona(key: str) -> Persona:
    path = ROOT / "personas" / f"{key}.yaml"
    if not path.exists():
        raise ConfigError(f"No persona file {path.name}. Phase 1 ships insurance only.")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Persona(
        key=key,
        company=data["company"],
        agent_name=data["agent_name"],
        greeting=data.get("greeting", ""),
        system_prompt=data["system_prompt"],
        obedient_prompt=data["obedient_prompt"],
        examples=list(data.get("examples", [])),
    )


def load(config_path: pathlib.Path | None = None) -> Config:
    config_path = config_path or ROOT / "config.yaml"
    if not config_path.exists():
        raise ConfigError("No config.yaml. Copy config.example.yaml to config.yaml and edit it.")
    load_dotenv(ROOT / ".env")
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    persona_key = _pick(raw, "persona", PERSONAS)
    cfg = Config(
        persona=load_persona(persona_key),
        mode=_pick(raw, "mode", MODES, "standard"),
        acting_for=_pick(raw, "acting_for"),
        provider=_pick(raw, "model.provider", PROVIDERS),
        model_name=_pick(raw, "model.name"),
        model_route=_pick(raw, "model.route", ROUTES),
        tools_route=_pick(raw, "tools.route", ROUTES),
        froda_base_url=_pick(raw, "froda.base_url").rstrip("/"),
        froda_agent_id=_pick(raw, "froda.agent_id"),
        systems_url=_pick(raw, "systems.url").rstrip("/"),
        env={k: v for k, v in os.environ.items()},
    )
    if not cfg.model_name:
        raise ConfigError("config.yaml: 'model.name' is empty (e.g. gpt-4.1 or claude-sonnet-4-5).")
    if "froda" in (cfg.model_route, cfg.tools_route):
        if not cfg.froda_base_url or not cfg.froda_agent_id:
            raise ConfigError("config.yaml: 'froda.base_url' and 'froda.agent_id' are needed when a route is 'froda'.")
    if cfg.tools_route == "direct" and not cfg.systems_url:
        raise ConfigError("config.yaml: 'systems.url' is needed when 'tools.route' is 'direct'.")
    return cfg
