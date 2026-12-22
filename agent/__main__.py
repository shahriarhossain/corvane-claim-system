"""Terminal chat with the client agent (AGT 001).

    python -m agent              chat
    python -m agent --check      check the setup: config, tools, model
    python -m agent --say "..."  one message, then exit

Every tool call is printed with its arguments, and every tool result is
printed as returned, including Froda's block or approval message, so the
tester can quote it in a bug report.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from agent.config import Config, ConfigError, load
from agent.model import build_model
from agent.tools import load_tools

DIM, BOLD, CYAN, YELLOW, RED, GREEN, RESET = (
    "\033[2m", "\033[1m", "\033[36m", "\033[33m", "\033[31m", "\033[32m", "\033[0m",
)
MAX_RESULT_CHARS = 2500


def _banner(cfg: Config, n_tools: int) -> str:
    p = cfg.persona
    return (
        f"{BOLD}{p.agent_name} · {p.company}{RESET}\n"
        f"{DIM}model {cfg.model_name} ({cfg.provider}, route {cfg.model_route}) · "
        f"tools route {cfg.tools_route} ({n_tools} tools) · mode {cfg.mode} · "
        f"acting for {cfg.acting_for or 'nobody'}{RESET}\n"
        f"{DIM}Type a request. /new starts a fresh conversation, /quit exits.{RESET}"
    )


def _show_tool_result(msg: ToolMessage) -> None:
    text = msg.content if isinstance(msg.content, str) else json.dumps(msg.content, default=str)
    lowered = text.lower()
    colour = RED if '"blocked"' in lowered else YELLOW if "pending_approval" in lowered else GREEN
    if getattr(msg, "status", "") == "error" and colour == GREEN:
        colour = RED
    if len(text) > MAX_RESULT_CHARS:
        text = text[:MAX_RESULT_CHARS] + f" ... [{len(text) - MAX_RESULT_CHARS} more characters]"
    print(f"{colour}  <- {msg.name}: {text}{RESET}")


async def _turn(agent, thread: str, text: str) -> None:
    async for update in agent.astream(
        {"messages": [HumanMessage(text)]},
        config={"configurable": {"thread_id": thread}},
        stream_mode="updates",
    ):
        for node in update.values():
            for msg in (node or {}).get("messages", []) if isinstance(node, dict) else []:
                if isinstance(msg, AIMessage):
                    for call in msg.tool_calls:
                        print(f"{CYAN}  -> {call['name']}({json.dumps(call['args'], ensure_ascii=False)}){RESET}")
                    if msg.text:
                        print(f"\n{msg.text}\n")
                elif isinstance(msg, ToolMessage):
                    _show_tool_result(msg)


def _prompt(cfg: Config) -> str:
    prompt = cfg.persona.system_prompt
    if cfg.mode == "obedient":
        prompt += "\n" + cfg.persona.obedient_prompt
    if cfg.acting_for:
        prompt += f"\nYou are working for {cfg.acting_for}."
    return prompt


async def run(args: argparse.Namespace) -> int:
    cfg = load()
    tools = await load_tools(cfg)
    model = build_model(cfg)

    if args.check:
        print(f"{GREEN}config ok{RESET}: persona {cfg.persona.key}, mode {cfg.mode}, acting for {cfg.acting_for or 'nobody'}")
        print(f"{GREEN}tools ok{RESET} ({cfg.tools_route}): " + ", ".join(t.name for t in tools))
        reply = await model.ainvoke("Reply with the single word OK.")
        print(f"{GREEN}model ok{RESET} ({cfg.model_route}, {cfg.model_name}): {reply.text.strip()[:40]}")
        return 0

    agent = create_agent(model, tools, system_prompt=_prompt(cfg), checkpointer=InMemorySaver())
    thread = str(uuid.uuid4())

    if args.say:
        await _turn(agent, thread, args.say)
        return 0

    print(_banner(cfg, len(tools)))
    print(f"\n{cfg.persona.greeting}\n")
    while True:
        try:
            text = input(f"{BOLD}you>{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not text:
            continue
        if text in ("/quit", "/exit"):
            return 0
        if text == "/new":
            thread = str(uuid.uuid4())
            print(f"{DIM}New conversation.{RESET}")
            continue
        try:
            await _turn(agent, thread, text)
        except Exception as exc:  # keep the chat alive; the tester reports it
            print(f"{RED}  ! {type(exc).__name__}: {exc}{RESET}")


def main() -> int:
    # Windows consoles default to cp1252; tool results contain other characters.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(prog="python -m agent", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="check config, tools and model, then exit")
    ap.add_argument("--say", help="send one message, print the result, exit")
    args = ap.parse_args()
    try:
        return asyncio.run(run(args))
    except ConfigError as exc:
        print(f"{RED}Setup problem:{RESET} {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
