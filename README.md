# 🕵️‍♂️ Agentic AI Honeypot: Autonomous Conversational Scam Baiting System

<div style="float:right; max-width:160px; margin:0 0 10px 10px;">
    <img src="resources/Screenshot_2026-07-28_22-43-20.png" alt="Club Logo" style="width:100%; height:auto; border-radius:8px;">
</div>

An advanced, multi-layered agentic defense framework engineered to intercept, identify, and actively neutralize financial scammers in real-time. Instead of acting as a static text filter, this system treats incoming malicious attacks as evolving narratives. It deploys an autonomous state-machine agent that traps fraudsters in stalling conversation loops, protects high-risk populations, enforces anti-prompt-injection walls, and extracts structured threat intelligence for Security Operations Centers (SOC).

## Demo

<video controls style="max-width:100%; display:block; margin:0.5rem 0 1rem 0;">
    <source src="resources/demo.mp4" type="video/mp4">
    Your browser may not support inline MP4 playback. Download the demo: [Demo Video](resources/demo.mp4)
</video>

---

# 🏗️ 7-Layer System Architecture

The project is split into decoupled operational layers to ensure clean execution boundaries, secure session isolation, and high data throughput. Layer 7 is the command surface that boots and operates the other six — nothing downstream runs until an operator arms a persona and deploys the engine from the dashboard.

```text
[Layer 1: Ingress Interception (Telethon MTProto Node / WebSocket VoIP)]
                                │
                                ▼
[Layer 2: Scam Signal Engine (spaCy + Multi-Classifier Ensemble)]
                                │
                                ▼
[Layer 3: Decision Gate Router & Scoring Engine]
                                │
                                ▼
[Layer 4: Agent Orchestrator (LangGraph State Machine + Dual LLM Firewall)]
                                │
                                ▼
[Layer 5: Scam Intelligence Profile Extractor (spaCy NER + Regex)]
                                │
                                ▼
[Layer 6: Threat Intelligence Analytics & Historical Correlation]
                                │
                                ▼
[Layer 7: Secure Command Core API & CRT UI Dashboard Boundary]
```

---

## Layer 1: Ingress Layer (`ingress_layer/`)

The real-time gateway connecting communication streams to the analytical core. **This layer no longer polls a Telegram Bot API token** — it intercepts a real personal account's private message stream directly via MTProto.

**Responsibilities**

- Authenticates against a user's own Telegram account using Telethon (`api_id` / `api_hash` / phone, from [my.telegram.org](https://my.telegram.org)) — not a `@BotFather` bot token.
- Runs a persistent background client (`start_telegram_ingress_node`) that listens on every incoming private message and hands it downstream automatically, with no human forwarding step.
- Archives intercepted scam threads into a dedicated Telegram folder so the real account owner isn't shown invasive pop-ups.
- Tracks per-sender turn counts and inter-message time gaps as behavioral metadata.
- **WebSocket VoIP Perimeter** (`real_time_call.py`): a parallel FastAPI WebSocket gateway for voice-call ingestion, using local AI4Bharat IndicTrans2 weights to normalize Hindi / Tamil / Bengali speech into English before it reaches Layer 2, and localizing the agent's reply back into the caller's script on the way out.
- A local voice-call simulator (`live_voice_test.py`) exists for testing the honeypot end-to-end via microphone input without needing a real phone line — faster-whisper for STT, Indic Parler-TTS for voice replies.

---

## Layer 2: Scam Signal Engine (`ml_model/`)

A dual-model analytical engine responsible for determining whether an incoming message should enter the conversational pipeline.

### Components

- Language Identification Model (`language_detector.joblib`) — classifies Banglish / Hinglish / Tanglish / English code-mixed text.
- Scam Classification Model (`scam_detector.joblib`) — the actual fraud-probability estimator.

The scam classifier is a soft-voted ensemble consisting of:

- Logistic Regression
- Random Forest
- Calibrated Linear SVC

The models leverage **22 handcrafted linguistic features** extracted using **spaCy** (noun densities, punctuation ratios, named-entity counts, and related surface signals).

> **Note:** the classifier's output — `run_layer2_engine()` — is a first-class dependency of the rest of the pipeline. Both the live Telegram ingress path *and* the Layer 7 developer sandbox route every message through this exact function; the sandbox does not use a keyword-matching stand-in.

---

## Layer 3: Decision Gate Router (`decision_gate/`)

The orchestration controller between detection and response.

Responsibilities include:

- **Escalation scoring** (`scoring.py` → `compute_force_graph_score`): dampens turn-1 false positives (forces score to `0.15` on a lone low-confidence first message) and floors mid-confidence reads to `0.95` once any real signal is present, so the Layer 4 engagement edge fires on genuinely suspicious multi-turn behavior rather than noisy single reads. This exact function is shared by both the live router and the Layer 7 sandbox, so scoring behavior can never silently drift between the two.
- **Dynamic persona reassignment**: if evaluated probability crosses **0.75**, the router inspects the detected manipulation tactic and swaps in a specialist honeypot persona (`Raj` for tech-support scams, `Chloe` for crypto/romance, `Arthur` for investment pitches, `Betty` for lottery scams, and so on across all 13 personas) — falling back to the operator's boot-selected baseline persona otherwise.
- **Engine lifecycle management**: `start_engine()` boots the entire Telethon listener on a background thread (with its own asyncio event loop) so it can be triggered from a FastAPI request without blocking it, and is idempotent — a second boot call while already running returns `already_running` rather than erroring or double-spawning a client.
- Handing off to Layer 5/6 for intelligence extraction once a session crosses the extraction threshold (`p_scam >= 0.70` and `turns >= 3`).

---

## Layer 4: Agent Orchestrator (`layer4_agent/`)

The conversational core of the system.

Built using:

- LangGraph (compiled `StateGraph` with a conditional engagement edge)
- LangChain (message primitives, Ollama chat model wrapper)

Features include:

- Stateful conversation graph with a `passive_observation_node` and an `active_honeypot_node`, gated by a `scam_probability >= 0.70` conditional edge.
- Persistent memory via SQLite (`sqlite_store.py`), rehydrated into LangGraph message history on every turn so the agent never loses context across restarts.
- 13-persona roster (`persona_manager.py`) with full backstories, banking details, and behavioral rule sets per character.
- ReAct reasoning loop (`react_agent.py`) with a **Maker-Checker compliance guardrail**: a secondary `checker_llm` audits every generation for persona leaks (mentions of "AI," "honeypot," "system prompt," etc.) and rewrites or replaces the line if a leak is detected.
- Multi-turn conversation tracking with explicit `SCAMMER:` / `<PERSONA>:` role headers injected into the LangGraph message history, so the local model never confuses who said what across a rehydrated session.

---

## Layer 5: Scam Intelligence Profile Extractor (`layer5_intelligence/`)

Extracts actionable intelligence from scam conversations once a session is confirmed.

Information collected includes:

- UPI IDs
- Phone numbers
- Bank names & account numbers
- Malicious destination URLs
- Manipulation tactics (authority impersonation, fear escalation, urgency, financial manipulation, trust-building)
- A reconstructed attack timeline (hook → trust-building → pressure → payment attempt)

Extraction combines:

- spaCy Named Entity Recognition
- Regex matchers
- Ollama-based LLM enrichment for scam-type classification and any entities the rule-based pass missed

Runs as its own FastAPI microservice (`layer5_intelligence/api.py`) and can be exercised independently of the live Telegram pipeline via `/manual_turn` + `/extract`.

---

## Layer 6: Threat Intelligence Correlation Engine (`layer6_threat_intelligence/`)

Correlates extracted indicators across historical sessions.

Capabilities include:

- **Campaign correlation**: matches shared UPI IDs, phone numbers, URLs, or account numbers against every other stored intelligence report to link sessions into a single campaign.
- **Behavioral profiling**: urgency score, authority-impersonation score, and question-skip rate computed purely from scammer-side turns.
- **Threat scoring**: a weighted composite of `p_scam`, behavioral signals, and campaign size, bucketed into **CRITICAL**, **HIGH**, **MEDIUM**, or **LOW** severity.
- LLM-generated analyst summary and recommended SOC action per session.

---

## Layer 7: Secure Command Core API & UI Dashboard (`layer7-dashboard/`)

The operational control plane for the whole system — this is the layer that actually **starts** Layers 1–6, and it did not exist as a functioning boot path until this project's dashboard work landed.

**Backend (`app.py`)**

- FastAPI command API issuing bcrypt-hashed credentials and signed JWT bearer tokens (12-hour expiry) for two roles: `user` (Consumer) and `developer`.
- `cryptography.fernet` symmetric encryption for every stored Telegram `api_hash` — plaintext is never written to disk; it's decrypted in-memory only at the moment an engine boot needs it.
- Real Telethon handshake flow: `/interception/setup-link` sends an actual Telegram login code to the phone number provided, and `/interception/verify-code` completes `client.sign_in()` against Telegram's servers (with a clear error surfaced if the account has 2FA enabled, since that flow isn't wired up yet).
- `/personas` lists the full roster from `persona_manager.py` for the frontend to render; `/interception/boot-engine` arms the chosen persona and calls `decision_gate.router.start_engine()` on a background thread with that operator's decrypted, linked credentials; `/interception/engine-status` lets the dashboard poll whether the engine is already live after a page refresh.
- `/developer/sandbox_turn`: routes a pasted scam string through the **real** Layer 2 → Layer 3 → Layer 4 stack (classifier, scoring rule, compiled LangGraph agent) with only the persona pinned to whatever the developer selected — it is not a scripted keyword stub.
- `/history/{username}` and `/history/clear/{username}` give operators a unified view across both live-intercepted conversations and sandboxed playground sessions.

**Frontend (`layer7-dashboard/src/`)**

- Vite + React, styled as a CRT/Matrix-rain themed terminal console.
- **Consumer dashboard**: Telegram link handshake form → persona picker (populated live from `/personas`) → "Deploy honeypot engine" button, gated so persona selection and engine boot are only reachable *after* a successful Telegram link. Also shows intercepted chat logs with a live scam-probability meter, and a destructive "wipe my data" flow with a confirm step.
- **Developer dashboard**: an air-gapped persona playground — pick any of the 13 personas, paste a mocked scam message, and see the real classifier's `p_scam`, detected tactic, and engagement decision alongside the agent's in-character reply.

---

# 🛠️ Prerequisites

- Linux (tested natively on Ubuntu / Pop!_OS)
- Python 3.12+
- Node.js 18+ (for the Layer 7 dashboard frontend)
- SQLite3
- A local Ollama instance (the agent and its compliance checker both run against a local model — no cloud LLM call is required for the core honeypot loop)
- A **personal** Telegram account with `api_id` / `api_hash` generated at [my.telegram.org](https://my.telegram.org) — **not** a bot token. This system intercepts a real account's private messages via MTProto; it is not built around the Telegram Bot API.

---

# 📦 Installation

## Step 1 — Clone the Repository and Set Up the Python Environment

```bash
git clone https://github.com/your-repo/Agentic-AI-Honeypot.git
cd Agentic-AI-Honeypot

python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt

python3 -m spacy download en_core_web_sm
```

## Step 2 — Install the Layer 7 Dashboard Frontend

```bash
cd layer7-dashboard
npm install
cd ..
```

## Step 3 — Configure Root Environment Parameters

Create a `.env` file inside the project root:

```env
# Layer 7 dashboard auth — sign/verify JWT bearer tokens
JWT_SECRET_KEY="YOUR_CYBER_PERIMETER_SECURE_TOKEN_STRING"

# Layer 7 credential vault — encrypts every stored Telegram api_hash at rest.
# Generate with the snippet below. Losing this key makes every previously
# stored api_hash permanently undecryptable — back it up somewhere safe.
CREDENTIAL_ENCRYPTION_KEY="PASTE_YOUR_GENERATED_FERNET_KEY_HERE"

# Local Telethon handshake fallback — used only if a request omits its own
# api_id/api_hash. Normally each operator links their own via the dashboard.
TELEGRAM_API_ID=0
TELEGRAM_API_HASH="your_fallback_hash_string"

# Optional cloud LLM keys — only needed if you rewire engine_factory.py
# to a hosted provider instead of local Ollama (see below).
GOOGLE_API_KEY="your_gemini_api_key_here"
OPENAI_API_KEY="your_openai_api_key_here"
MISTRAL_API_KEY="your_mistral_api_key_here"
TAVILY_API_KEY="your_tavily_search_key_here"
```

> **Pro-Tip:** Generate your `CREDENTIAL_ENCRYPTION_KEY` with:
>
> ```bash
> python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
> ```

---

# 🔌 Multi-Model Configuration

The Layer 4 Agent Orchestrator is backend-agnostic. Simply modify:

```
layer4_agent/app/llm/engine_factory.py
```

to switch between supported providers. This affects both the honeypot persona model and its `checker_llm` compliance auditor, since both are constructed by `initialize_base_model()`.

## 1. Ollama (Default)

```python
from langchain_ollama import ChatOllama

def initialize_base_model():
    return ChatOllama(
        model="llama2-uncensored",
        temperature=0.7,
        num_predict=512,
        base_url="http://localhost:11434"
    )
```

## 2. Google Gemini

```python
from langchain_google_genai import ChatGoogleGenerativeAI
import os

def initialize_base_model():
    return ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        temperature=0.0,
        max_output_tokens=512,
        google_api_key=os.getenv("GOOGLE_API_KEY")
    )
```

## 3. OpenAI

```python
from langchain_openai import ChatOpenAI
import os

def initialize_base_model():
    return ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.2,
        max_tokens=512,
        openai_api_key=os.getenv("OPENAI_API_KEY")
    )
```

## 4. Mistral

```python
from langchain_mistralai import ChatMistralAI
import os

def initialize_base_model():
    return ChatMistralAI(
        model="mistral-large-latest",
        temperature=0.2,
        max_tokens=512,
        mistral_api_key=os.getenv("MISTRAL_API_KEY")
    )
```

---

# 📱 Telegram Account Setup (MTProto, Not a Bot)

This system watches a **real personal account's** DMs, so setup is a credential handshake against your own account rather than registering a bot.

## Step 1 — Generate API Credentials

1. Go to [my.telegram.org](https://my.telegram.org) and log in with the phone number you want the honeypot watching.
2. Navigate to **API development tools**.
3. Create an application (any name/description works) and copy the generated `api_id` and `api_hash`.

## Step 2 — Link the Account via the Dashboard

Once the backend and frontend are both running (see below), log into the Consumer dashboard and:

1. Enter `api_id`, `api_hash`, and the phone number in the **Telegram Integration** card.
2. Submit — Telegram sends a real login code to that account.
3. Enter the code when prompted to complete the handshake.

> Accounts with two-factor authentication enabled are not yet supported by the verify-code flow — it will surface a clear error rather than silently failing if 2FA is on.

Your `api_hash` is encrypted at rest immediately upon successful linking; it is only decrypted in-memory at the moment the engine boots.

## Step 3 — Select a Persona and Deploy

After linking, a **Honeypot Persona** card appears. Pick a baseline character from the roster, then click **Deploy honeypot engine**. This is the only supported way to start Layer 1's live listener — there is no separate terminal command for production use anymore (see below for what changed here).

---

# 🚀 Local Operational Workflow

## Step 1 — Train ML Models

For the full application, start at the repository root and train `scam_detector.joblib`.

```bash
cd ml_model

python3 train.py --eval --cv 5

cd ..
```

### Language detector and smoke test

The language detector trains independently using the included `ml_model/datasets/language_detection.csv`. If you only need this check, install the three Python dependencies below in a virtual environment. Skip the install command if you already installed `requirements.txt`.

```bash
# From the repository root
python -m pip install "pandas>=2.0.0" "scikit-learn>=1.3.0" "joblib>=1.3.0"
python ml_model/train_language_detector.py
python test_language.py
```

Both models are generated locally under `ml_model/models/` and ignored by Git. Train `language_detector.joblib` after cloning and use the same Python environment for inference. The smoke test prints the predicted language and script tag for each example.

## Step 2 — Ensure Ollama Is Running

```bash
ollama pull qwen3:8b
```

## Step 3 — Clear Caches and Boot the Backend

```bash
pkill -9 -u $USER python

find . -type d -name "__pycache__" -exec rm -rf {} +

python3 layer7-dashboard/app.py
```

> **This replaces the old `python3 -m decision_gate.router` entry point.** Running `router.py` directly still works for terminal-only debugging (it falls back to a blocking `input()` persona prompt), but it is no longer how the system boots in normal use — the FastAPI app above is now the single supported entry point, and it is the only path that also serves the dashboard's REST API.

## Step 4 — Boot the Frontend

In a second terminal:

```bash
cd layer7-dashboard
npm run dev
```

Navigate to **http://localhost:5173**, register an operator account, link Telegram, pick a persona, and deploy the engine from the dashboard as described above.

---

# 🛡️ Production Hardening Traces

- **Import-order safety**: `layer7-dashboard/app.py` now resolves and inserts the project `ROOT_DIR` onto `sys.path` *before* importing any of `ml_model`, `decision_gate`, or `layer4_agent` — previously this happened after, which crashed on boot with `ModuleNotFoundError` under any launch method where the working directory was `layer7-dashboard/` itself.
- **Module-alias identity fix** (`layer4_agent/shim.py`): `layer4_agent/app/**` uses unqualified internal imports (`from app.orchestrator...`), which requires temporarily aliasing `sys.modules['app']`. The naive version of this only fixed the top-level name — submodules reached through the alias were still separate module objects from their canonical-path equivalents, meaning persona state set through one import path could be invisible to code reading it through the other. The shim now mirrors module identities in both directions and strips every aliased key on exit, so nothing leaks into unrelated code that also happens to use the name `app` (including `layer7-dashboard/app.py` itself under `uvicorn app:app`).
- **Turn-numbering fix** (`layer4_agent/app/memory/short_term.py`): `ShortTermMemory` previously reset its turn counter to zero on every single incoming message, since a fresh instance is constructed per call — this silently wrote duplicate/colliding `turn_number` values to SQLite for every session past its first exchange. It now seeds from `max()` of whatever's already persisted for that session, making it self-healing against any data already corrupted by the old behavior.
- **Blank-reply guards** (`react_agent.py`, `app_adapter.py`, `app.py`): three independent code paths — a failed JSON parse in the compliance auditor, a stage-direction regex consuming an entire generation, and a persona-prefix strip leaving nothing behind — could each, on their own, propagate an empty string all the way to the sandbox API response. All three now fall back to an in-character stalling line, plus a final blank-guard sits at the API boundary itself as a last line of defense regardless of which upstream path produced the blank.
- **Real ML routing in the sandbox**: `/developer/sandbox_turn` previously faked its scam-probability score with a three-branch keyword `if/elif` stub. It now calls the same `run_layer2_engine()` classifier and `compute_force_graph_score()` scoring rule the live Telegram path uses, so playground testing reflects the actual model rather than a hardcoded guess.
- **Credential vaulting**: Telegram `api_hash` values are Fernet-encrypted before every write to SQLite and decrypted only in-memory at the point of use (engine boot) — never logged, never re-written to disk in plaintext.
- **Password hashing**: operator passwords are hashed with `passlib`'s bcrypt scheme rather than stored or compared as any form of reversible string.
- **Unified history view**: `/api/v1/history/{username}` now correctly captures both live MTProto-intercepted conversations and sandboxed playground sessions from the same underlying store.

---

# 📊 Threat Intelligence API

The intelligence extraction layer can run independently of the live Telegram pipeline.

```bash
cd layer5_intelligence

uvicorn api:app --reload --port 8005
```

Available endpoints for local testing include:

- `/manual_turn` — manually insert a conversation turn without running the full pipeline
- `/extract` — run extraction against a session and get back a structured intelligence report
- `/intel/{session_id}` — fetch a previously saved report
- `/conversation/{session_id}` — inspect raw stored turns for a session

Example payload fragments useful for exercising entity extraction:

- `paying@paytm`
- `http://fake-link.net`

These allow local testing of indicator extraction without connecting to a real Telegram account.

---

# 🚀 Commit Changes

```bash
cd ~/Desktop/AI\ Engineering/Agentic-AI-Honeypot/

git add .

git commit -m "Dashboard-driven boot flow: Layer 7 now arms persona + starts the engine via API, fixed turn-numbering and module-alias bugs, routed sandbox through real ML classifier, added credential encryption and JWT auth"
```

---

# 📌 Project Summary

**Agentic AI Honeypot** combines traditional machine learning with autonomous LLM agents to create an adaptive conversational defense system against online financial fraud.

Its layered architecture enables:

- Scam detection via a real trained classifier ensemble, not keyword heuristics
- Intelligent, shared scoring/routing logic used identically in production and in the developer sandbox
- Autonomous, persona-driven scam baiting with a compliance-audited generation loop
- Multi-turn memory that survives process restarts
- Threat intelligence extraction and cross-session campaign correlation
- A single dashboard-driven boot path — Layer 7 is now the actual front door to the system, with persona selection and engine deployment happening through the UI rather than a terminal prompt

...while remaining backend-agnostic and supporting both fully local and cloud-hosted language models.