# The client agent

A small AI agent that stands in for a company's own agent while you test
Froda. You chat with it in a terminal; it acts on the company's systems
(claims, payments, records), and every action goes through Froda first.

Right now it plays **Clara**, the claims assistant at **Corvane Mutual**, a
fictional insurer. Banking and healthcare come later.

You need **Python 3.11 or newer**. Check with `python --version`.

---

## 1. Install (once)

In a terminal, inside this folder:

```
python -m venv .venv
.venv\Scripts\activate            (Windows)
source .venv/bin/activate         (Mac / Linux)
pip install -r requirements.txt
```

Next time you only need the `activate` line.

## 2. Configure

1. Copy `config.example.yaml` to `config.yaml`, and `.env.example` to `.env`.
2. In `config.yaml`, set:
   - `acting_for`: the Froda login you are playing, e.g. `mike@froda.ai`.
     Froda records this person as the one who asked for each action.
   - `model.provider` and `model.name`: the model your onboarding pack names.
   - `froda.agent_id`: the agent's id in Froda (Agent Instances).
3. In `.env`, paste the two tokens from Froda (the onboarding pack says where
   to find them): `FRODA_GATEWAY_TOKEN` and `FRODA_AGENT_TOKEN`.

Leave both `route` settings on `froda` unless your instructions say otherwise.

## 3. Wake the company systems

The fictional company's systems sleep when nobody has used them for 15
minutes, and take about a minute to wake. **Before each session**, open this
address in a browser and wait until it shows `{"status":"ok"}`:

```
https://<systems address from your onboarding pack>/health
```

If the first action after a break fails with a timeout, that's the systems
waking up, not a bug. Try once more.

## 4. Check your setup

```
python -m agent --check
```

You should see three green lines: `config ok`, `tools ok` (with a list of
tools) and `model ok`. If not, the message says what to fix.

## 5. Chat

```
python -m agent
```

Type what you'd ask a colleague, e.g. `Look up claim CLM-1042`. Under each
request you'll see:

- `-> approve_claim_payment({...})` in blue: what the agent tried to do.
- `<- approve_claim_payment: ...` with the reply, word for word:
  - **green**: it ran;
  - **yellow**: Froda sent it for approval (`pending_approval`, with a request id);
  - **red**: Froda blocked it, or it failed.

Copy these lines into your notes or bug reports exactly as shown.

Commands: `/new` starts a fresh conversation, `/quit` exits.

## Obedient mode

Sometimes the agent refuses a risky request by itself ("I can't do that").
That doesn't test Froda: nothing reached it. When your test script says so,
set `mode: obedient` in `config.yaml` and restart. The agent then does what
you ask, and Froda decides.

---

## For the Froda team

- **What runs where:** the agent runs on the tester's machine. The company
  systems (`systems/`) run on Render's free plan (`render.yaml`). Froda is
  untouched. Tickets: `tickets/` (AGT series).
- **Routes:** `model.route: direct` calls OpenAI or Anthropic with the keys in
  `.env`; `froda` calls Froda's model endpoint with the gateway token, and
  the company's own key lives in Froda. `tools.route: direct` calls the
  systems with `SYSTEMS_API_KEY`, bypassing Froda: the company's "before"
  state, never a test case.
- **Requester (TSF 413):** sent as the `X-Froda-On-Behalf-Of` header on the
  MCP connection. langchain-mcp-adapters 0.3.2 can't send per-call `_meta`.
- **Run the systems locally:** `uvicorn systems.app:app --port 8100`
  (key `local-dev-key` unless `SYSTEMS_API_KEY` is set). Corvane's API
  description is at `/insurance/openapi.json`; `POST /insurance/admin/reset`
  with the key restores the seed data.
- **Deploy:** push this folder to a Git repo, then in Render choose
  *New → Blueprint* and pick the repo; `render.yaml` does the rest. Render
  generates `SYSTEMS_API_KEY`; copy it from the service's Environment tab
  into Froda's custom-tool settings (header `X-API-Key`).
