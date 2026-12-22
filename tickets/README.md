# AGT tickets — the test client agent

Tickets for the client agent that stands in for a customer's own AI agent
during testing and demos (epic: TSF 408). This agent isn't Froda product, so
its work is numbered here, apart from the TSF product series (product owner,
2026-12-21).

- **Name:** `AGT NNN. <what it delivers>.md`, three digits, sequential, never
  reused. AGT 001 was TSF 409.
- **Format:** the same as a TSF ticket: plain-English problem first, worked
  example, verified technical section, acceptance, decisions, open questions.
- **What goes here:** the agent itself, its personas, the fictional companies'
  systems and data, their deployment on Render, the chat UI.
- **What doesn't:** anything that changes Froda (backend, frontend, packs).
  If agent work shows that Froda needs a change, that's a TSF ticket, linked
  from here. AGT work never touches `product/backend` or `product/frontend`.
- **Bugs the tester finds** go in the vertical's `qa/<vertical>/bugs/` (see
  `qa/README.md`), whether they turn out to be Froda's or the agent's. An
  agent bug that needs real work becomes an AGT ticket.

| Ticket | What | Status |
|---|---|---|
| [AGT 001](AGT%20001.%20The%20client%20agent%20—%20one%20LangGraph%20agent,%20three%20fictional%20companies,%20swappable%20model.md) | The client agent: one LangGraph agent, three personas, swappable model, fake company systems | Phase 1 built, not deployed |
