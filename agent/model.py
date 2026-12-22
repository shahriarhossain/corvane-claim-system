"""The chat model: OpenAI or Anthropic, called directly or through Froda."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel

from agent.config import Config, ConfigError

#: Froda picks the provider from the model name; these go to OpenAI, anything
#: else to Anthropic (backend routes_llm_gateway.py OPENAI_MODEL_PREFIXES).
FRODA_OPENAI_PREFIXES = ("gpt-", "o1-", "o3-", "o4-", "chatgpt-")


def build_model(cfg: Config) -> BaseChatModel:
    if cfg.model_route == "froda":
        return _through_froda(cfg)
    if cfg.provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=cfg.model_name,
            api_key=cfg.secret("OPENAI_API_KEY", "model.route is direct and model.provider is openai"),
        )
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(
        model=cfg.model_name,
        api_key=cfg.secret("ANTHROPIC_API_KEY", "model.route is direct and model.provider is anthropic"),
        max_tokens=2048,
    )


def _through_froda(cfg: Config) -> BaseChatModel:
    """Froda's model endpoint is OpenAI-compatible for both providers.

    The company's own provider key is stored in Froda (LLM credentials); the
    agent only holds Froda's gateway token.
    """
    goes_to_openai = cfg.model_name.lower().startswith(FRODA_OPENAI_PREFIXES)
    if goes_to_openai != (cfg.provider == "openai"):
        raise ConfigError(
            f"model.provider is '{cfg.provider}' but Froda will send '{cfg.model_name}' to "
            f"{'OpenAI' if goes_to_openai else 'Anthropic'} (it decides by the name's prefix). "
            "Fix the provider or the model name."
        )
    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=cfg.model_name,
        base_url=f"{cfg.froda_base_url}/v1/llm",
        api_key=cfg.secret("FRODA_GATEWAY_TOKEN", "model.route is froda"),
        default_headers={"X-Froda-Agent-Id": cfg.froda_agent_id},
    )
