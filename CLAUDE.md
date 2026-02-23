# CLAUDE.md — Project Context for Claude Code

This file gives Claude Code the context it needs to work effectively in this repository.

## What This Project Is

A **T-Mobile mock AI customer service agent** built entirely from scratch in Python, without any agentic frameworks (no LangChain, no LlamaIndex, no AutoGen). The goal is to understand every layer of an AI agent pipeline by building it manually.

## Tech Stack

| Component | Technology |
|-----------|-----------|
| LLM (NLU + NLG) | Ollama (`llama3.1`) running locally on `localhost:11434` |
| Embeddings (RAG) | Ollama (`nomic-embed-text`) |
| Vector Store (RAG) | ChromaDB (local, no server, persists to `src/rag/chroma_store/`) |
| Database | JSON file (`src/database/data.json`) — no SQL |
| Config | `config.yaml` at project root |
| Language | Python 3.10+ |
| Run command | `cd src && python main.py` from project root |

## Architecture — The Pipeline

```
User Input
    ↓
[NLU]  src/nlu/understanding.py
  → Ollama call with JSON format=true
  → Extracts: intent (string), entities (dict), confidence (float)

    ↓ nlu_result dict
[State Manager]  src/state/manager.py
  → Stores NLU result, extracts phone number to state
  → Tracks: escalation_flags, user_phone_number, has_greeted, conversation_history

    ↓ nlu_result (with original_input attached by main.py)
[Orchestrator]  src/orchestrator/engine.py
  → Rule-based: intent string → tool function (no LLM decision)
  → Calls the appropriate tool from ToolRegistry
  → Calls _retrieve_rag_context(query) → passes to NLG
  → Checks for first-time phone number → fetches account info for greeting
  → Returns orchestration_result dict

    ↓ tool call
[Tools]  src/tools/tmobile_tools.py
  → Phone numbers normalized via phone_utils.normalize_phone_number()
  → Reads/writes src/database/data.json via MockDatabase
  → Returns structured dict (or {"error": "..."})

    ↓ in parallel with tools
[RAG Retriever]  src/rag/retriever.py
  → Embeds query with nomic-embed-text (via Embedder)
  → Queries ChromaDB vector store for top-k similar chunks
  → Filters by cosine distance threshold (0.7)
  → Returns formatted context string

    ↓ orchestration_result (has tool_result + rag_context)
[NLG]  src/nlg/generation.py
  → Builds prompt: conversation history + tool result + RAG context + greeting instruction
  → Strips rag_context and account_info from the JSON blob sent to LLM (keeps prompt clean)
  → Calls Ollama for text generation
  → Returns natural language response string
```

## Key Design Decisions

1. **Rule-based orchestration**: The LLM never chooses which tool to call. Intent → tool mapping is deterministic Python code in `src/tools/registry.py`. This is intentional for safety and auditability.

2. **RAG is additive**: RAG does not replace tool results — it supplements them. Every NLG response is grounded in both real account data (from tools) and relevant knowledge (from RAG).

3. **RAG indexes at startup**: Knowledge base docs are embedded and stored in ChromaDB once. Subsequent runs reuse the stored index unless `chroma_store/` is deleted.

4. **Escalation**: After 5 confusion/error flags (tracked in `StateManager.state.escalation_flags`), the agent escalates to a human. Flags are raised for: low NLU confidence, unclear intent, missing required params, tool errors.

5. **Phone number normalization**: All tool methods normalize phone numbers via `phone_utils.normalize_phone_number()` before database lookups. `5550101` → `555-0101`.

6. **First-contact greeting**: When a phone number is detected for the first time in a session (`has_greeted` context key), the orchestrator fetches full account info and sets `should_greet=True`. NLG uses this to introduce the customer by name.

## File Responsibilities

| File | Responsibility |
|------|---------------|
| `src/main.py` | Startup, initialization, main conversation loop, `process_input()` |
| `src/nlu/understanding.py` | Ollama NLU call, intent/entity extraction, JSON parsing |
| `src/state/manager.py` | In-memory session state, escalation tracking, history |
| `src/orchestrator/engine.py` | Rule-based routing, RAG retrieval, error handling |
| `src/tools/registry.py` | Intent → tool function mapping + required param definitions |
| `src/tools/tmobile_tools.py` | All T-Mobile business logic (7 tools) |
| `src/tools/phone_utils.py` | Phone number normalization and validation |
| `src/rag/embedder.py` | Text → embedding vector via Ollama API |
| `src/rag/vector_store.py` | ChromaDB wrapper (add, query, count) |
| `src/rag/retriever.py` | Index knowledge base docs, retrieve + format context |
| `src/knowledge/*.md` | T-Mobile knowledge documents (plans, FAQ, troubleshooting, policies) |
| `src/nlg/generation.py` | Build NLG prompt (with RAG context), Ollama call, fallback templates |
| `src/database/mock_db.py` | JSON database CRUD operations |
| `src/database/data.json` | Mock customer data (accounts, lines, plans, usage) |
| `config.yaml` | All configuration: Ollama, agent behavior, RAG settings |

## Intents Supported

| Intent | Tool Called | Required Entities |
|--------|------------|------------------|
| `check_data_usage` | `get_data_usage()` | `phone_number` |
| `check_current_plan` | `get_current_plan()` | `phone_number` |
| `change_plan` | `change_plan()` | `phone_number`, `plan_name` |
| `add_line` | `add_line()` | `phone_number`, `new_phone_number` |
| `remove_line` | `remove_line()` | `phone_number` |
| `list_available_plans` | `list_available_plans()` | (none) |
| `get_account_info` | `get_account_info()` | `phone_number` |
| `general_question` | (no tool — RAG only) | (none) |
| `unclear` | (escalation flag raised) | — |

## Test Data

Phone numbers available in `src/database/data.json`:

| Phone | Account | Plan | Data Used |
|-------|---------|------|-----------|
| `555-0101` | ACC001 (John Smith) | Magenta | 15.5/50 GB |
| `555-0102` | ACC001 (John Smith) | Magenta MAX | 78.2/100 GB |
| `555-0201` | ACC002 (Sarah Johnson) | Essentials | 8.1/30 GB |

## How to Run

```bash
# From project root
cd src
python main.py
```

## How to Re-index Knowledge Base

After editing any `.md` file in `src/knowledge/`:

```bash
# Delete the ChromaDB store to force re-indexing on next startup
rm -rf src/rag/chroma_store
cd src && python main.py
```

## Adding a New Intent

1. Add intent string to `valid_intents` list in `src/nlu/understanding.py`
2. Add tool method in `src/tools/tmobile_tools.py`
3. Map intent → method in `src/tools/registry.py` (`intent_to_tool`)
4. Define required parameters in `src/tools/registry.py` (`intent_required_params`)

## Adding Knowledge Base Content

1. Create or edit a `.md` file in `src/knowledge/`
2. Use `##` headers to separate sections (each section becomes one RAG chunk)
3. Delete `src/rag/chroma_store/` and restart to re-index

## Common Issues

| Issue | Fix |
|-------|-----|
| `Cannot connect to Ollama` | Run `ollama serve` or check it's running |
| `nomic-embed-text not found` | Run `ollama pull nomic-embed-text` |
| `llama3.1 not found` | Run `ollama pull llama3.1` |
| RAG not retrieving results | Delete `chroma_store/` and re-index |
| Import errors | Ensure you run from `src/` directory: `cd src && python main.py` |
