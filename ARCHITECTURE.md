# Architecture Documentation

## System Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    T-MOBILE AI AGENT                        │
│                Text-Based Customer Service                  │
└─────────────────────────────────────────────────────────────┘

┌─────────────┐
│    USER     │  "Why is my data slow?" / "Check usage for 5550101"
└──────┬──────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│  NLU MODULE  (src/nlu/understanding.py)                     │
│  - Ollama LLM call with format=json                        │
│  - Extracts: intent, entities, confidence, reasoning       │
│  - main.py attaches original_input to the result           │
└──────┬──────────────────────────────────────────────────────┘
       │
       │  nlu_result = {
       │    "intent": "check_data_usage",
       │    "entities": {"phone_number": "555-0101"},
       │    "confidence": 0.92,
       │    "original_input": "Check usage for 5550101"   ← attached by main.py
       │  }
       ▼
┌─────────────────────────────────────────────────────────────┐
│  STATE MANAGER  (src/state/manager.py)                      │
│  - Stores NLU result                                        │
│  - Auto-extracts phone_number into state                   │
│  - Tracks escalation_flags, conversation_history           │
│  - Tracks context: has_greeted, account_info               │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│  ORCHESTRATOR  (src/orchestrator/engine.py)                 │
│  - Validates confidence threshold (≥ 0.6)                  │
│  - Maps intent → tool via predefined RULES (not LLM)       │
│  - Validates required entities are present                 │
│  - First-contact: fetches account info → greeting flag     │
│  - Calls RAG retriever before returning to NLG             │
│  - Handles errors and escalation flags                     │
└──────┬─────────────────────────────┬────────────────────────┘
       │                             │
       │ Tool path                   │ RAG path (runs on every turn)
       ▼                             ▼
┌────────────────────┐   ┌──────────────────────────────────────┐
│  TOOL REGISTRY     │   │  RAG RETRIEVER  (src/rag/retriever.py)│
│  Intent → Function │   │  1. Embed the query with Ollama       │
│  - check_data_usage│   │     (nomic-embed-text model)          │
│  - check_plan      │   │  2. Query ChromaDB vector store       │
│  - change_plan     │   │  3. Filter by cosine distance ≤ 0.7   │
│  - add_line        │   │  4. Return top-3 relevant chunks      │
│  - remove_line     │   │  5. Format as readable context string │
│  - list_plans      │   └──────────────┬───────────────────────┘
│  - get_account_info│                  │
└──────┬─────────────┘                  │  rag_context =
       │                               │  "Relevant T-Mobile knowledge:
       ▼                               │   [Data Overage Policy]
┌────────────────────┐                 │   T-Mobile does not charge..."
│  TMOBILE TOOLS     │                 │
│  - Normalizes phone│                 │
│    numbers first   │                 │
│  - Reads/writes    │                 │
│    data.json       │                 │
└──────┬─────────────┘                 │
       │                               │
       │ tool_result = {               │
       │   "used_gb": 15.5,            │
       │   "limit_gb": 50, ...}        │
       │                               │
       └──────────────┬────────────────┘
                      │
                      │  orchestration_result = {
                      │    "status": "success",
                      │    "tool_result": { ... },   ← real account data
                      │    "rag_context": "...",      ← relevant knowledge
                      │    "should_greet": false,
                      │    "account_info": null
                      │  }
                      ▼
┌─────────────────────────────────────────────────────────────┐
│  STATE MANAGER  (stores tool result + completes turn)       │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────────────────────────────────────────────────────┐
│  NLG MODULE  (src/nlg/generation.py)                        │
│  Builds prompt with THREE sources of context:               │
│    1. Conversation history (last 2 turns)                   │
│    2. Tool result (actual account data from database)       │
│    3. RAG context (policy/FAQ knowledge base)               │
│  Ollama generates the final natural language response       │
└──────┬──────────────────────────────────────────────────────┘
       │
       ▼
┌─────────────┐
│    USER     │  "You've used 15.5GB of 50GB (31%). Speeds may
└─────────────┘   slow after 50GB but you won't be charged extra."
```

---

## The RAG Pipeline in Detail

RAG (Retrieval-Augmented Generation) prevents the LLM from "hallucinating" answers
about T-Mobile policies and plans. Instead of relying on the LLM's training data,
every response is grounded in real documents stored in a local vector database.

### How It Works Step by Step

```
STARTUP (runs once per agent session):
════════════════════════════════════════════════════════════════

src/knowledge/*.md files
    │
    │  retriever.py reads each file,
    │  splits it by "##" section headers
    │  → each section = one "chunk"
    ▼
41 text chunks
    │
    │  embedder.py calls Ollama nomic-embed-text for each chunk
    │  → converts text to a 768-dimensional vector
    │    (a list of 768 floats representing the chunk's meaning)
    ▼
ChromaDB vector store  (src/rag/chroma_store/ on disk)
    │
    │  Stored: chunk text + its 768-dim embedding + metadata
    │          {source: "plans.md", category: "plans", title: "Magenta MAX Plan Overview"}
    ▼
Index persists to disk — not re-computed on subsequent restarts

═══════════════════════════════════════════════════════════════

PER REQUEST (runs on every user turn):
════════════════════════════════════════════════════════════════

User asks: "Do you charge overage fees?"
    │
    │  orchestrator._retrieve_rag_context(query)
    ▼
embedder.embed("Do you charge overage fees?")
    │
    │  → [0.23, -0.81, 0.44, ...]   (768-dimensional query vector)
    ▼
vector_store.query(query_embedding, n_results=3)
    │
    │  ChromaDB computes cosine distance between
    │  query vector and all 41 stored chunk vectors
    │  → returns top-3 closest matches
    ▼
Filter: only keep results where distance ≤ 0.7
    │
    │  Result 1: "Data Policy - No Overages" (dist=0.31) ← very relevant
    │  Result 2: "How do I check my data usage?" (dist=0.55) ← somewhat relevant
    │  Result 3: "Magenta MAX Plan Overview" (dist=0.72) ← borderline, filtered if > 0.7
    ▼
retriever.format_context(results)
    │
    │  → "Relevant T-Mobile knowledge:
    │
    │     [Data Policy - No Overages]
    │     T-Mobile does not bill customers for data overages.
    │     Customers are never charged more than their monthly plan..."
    ▼
Injected into NLG prompt alongside tool results
```

### Why Cosine Distance?

Cosine distance measures the *angle* between two vectors, not their magnitude.
Two sentences with the same meaning but different wording will have similar
direction in embedding space, and therefore a small cosine distance (close to 0).

```
"Do you charge overage fees?"     → vector A
"T-Mobile does not charge extra"  → vector B
cosine_distance(A, B) = 0.31      ← small = semantically similar ✓

"Do you charge overage fees?"     → vector A
"How to enable Wi-Fi calling"     → vector C
cosine_distance(A, C) = 1.45      ← large = semantically different, filtered out
```

### Two Modes of RAG

**Mode 1: RAG supplements a tool result**
Used when intent is a known action (check_data_usage, change_plan, etc.)

```
User: "What is my current plan for 555-0101?"

Tool result:    {"plan_name": "Magenta", "monthly_cost": 70.00, ...}
RAG context:    "Magenta Plan Overview: includes 50GB premium data,
                 Netflix Basic, 5GB hotspot..."

NLG sees both → Response mentions real account data AND relevant plan details
```

**Mode 2: RAG is the only answer source**
Used when intent is `general_question` (no tool to call)

```
User: "Why is my internet slow?"

Tool result:    (none — no tool maps to this intent)
RAG context:    "Data Not Working: If your data is not working, first check
                 if you have exceeded your high-speed threshold..."

NLG sees RAG context only → Response is grounded entirely in knowledge base
```

---

## Data Flow Examples

### Example 1: Tool Query with RAG Enrichment

```
[1] User Input:
    "How much data have I used on 5550101?"
                                 ↑ note: no dash

[2] main.py attaches original_input to NLU result:
    nlu_result["original_input"] = "How much data have I used on 5550101?"

[3] NLU Output:
    {
      "intent": "check_data_usage",
      "entities": {"phone_number": "5550101"},   ← raw, no dash yet
      "confidence": 0.95,
      "original_input": "How much data have I used on 5550101?"
    }

[4] State Update:
    - NLU result stored
    - user_phone_number = "5550101" (will be normalized later by tools)

[5] Orchestrator:
    - confidence 0.95 > 0.6 ✓
    - intent → get_data_usage()
    - required param "phone_number" ✓ (present in entities)
    - has_greeted? NO → will fetch account info for greeting

[6] Phone Normalization (phone_utils.py):
    "5550101" → strip non-digits → "5550101" → "555-0101"

[7] Tool Execution:
    get_data_usage(phone_number="555-0101", period="current_month")
    → database lookup → {used_gb: 15.5, limit_gb: 50, remaining_gb: 34.5}

[8] Account Info Fetch (first contact):
    get_account_info("555-0101")
    → {account_holder: "John Smith", account_id: "ACC001", lines: [...]}
    → should_greet = True, has_greeted stored in state

[9] RAG Retrieval:
    query = "check_data_usage 555-0101"
    → embed → ChromaDB search
    → returns: "Data Overage Policy", "How do I check my data usage?"
    → rag_context = "Relevant T-Mobile knowledge: [Data Overage Policy]
                     T-Mobile does not charge overage fees..."

[10] State Update:
    - tool result stored
    - turn completed

[11] NLG receives:
    {
      status: "success",
      tool_result: {used_gb: 15.5, limit_gb: 50, ...},
      should_greet: true,
      account_info: {account_holder: "John Smith", ...},
      rag_context: "Relevant T-Mobile knowledge: ..."
    }

[12] NLG builds prompt (three layers):
    - Greeting instruction: "Start with Hi John Smith..."
    - Tool result: actual usage numbers
    - RAG context: overage policy explanation

[13] Response:
    "Hi John Smith! You've used 15.5GB out of your 50GB limit this
     month (31%). You have 34.5GB remaining. Just so you know,
     T-Mobile never charges overage fees — if you hit 50GB, speeds
     may slow temporarily but you won't see extra charges."
```

### Example 2: General Question Answered by RAG Only

```
[1] User Input:
    "Why is my internet so slow?"

[2] NLU Output:
    {
      "intent": "general_question",
      "entities": {},
      "confidence": 0.85,
      "original_input": "Why is my internet so slow?"
    }

[3] Orchestrator:
    - Intent = "general_question" → no tool to call
    - Calls _retrieve_rag_context("Why is my internet so slow?")

[4] RAG Retrieval:
    query = "Why is my internet so slow?"
    → embed → ChromaDB cosine search across 41 chunks
    → returns:
      [dist=0.28] "Data Not Working" (troubleshooting.md)
      [dist=0.41] "Data Overage Policy" (policies.md)
      [dist=0.55] "How do I check my data usage?" (faq.md)

[5] Format context:
    rag_context = """
    Relevant T-Mobile knowledge:

    [Data Not Working]
    Slow internet could be caused by: exceeded high-speed threshold
    (30GB on Essentials, 50GB on Magenta), weak coverage area,
    or exhausted hotspot allowance...

    [Data Overage Policy]
    Once a customer reaches their high-speed data threshold, speeds
    may be reduced to 3G during congestion. Magenta MAX is never throttled.
    """

[6] NLG receives:
    {
      status: "general_question",
      rag_context: "Relevant T-Mobile knowledge: [Data Not Working]..."
      (no tool_result — this is RAG-only)
    }

[7] Response:
    "Slow data could mean you've hit your plan's high-speed threshold.
     On Magenta, that's 50GB — after that speeds may reduce during
     busy periods. Check your usage and if you're approaching 50GB,
     upgrading to Magenta MAX gives you truly unlimited speeds."
```

### Example 3: Escalation Scenario

```
[Turn 1]
User: "I want to change something"
NLU: {intent: "unclear", confidence: 0.3}
→ Raise Flag #1 (unclear intent)
Response: "I didn't quite understand. Could you clarify?"

[Turn 2]
User: "You know, the thing"
NLU: {intent: "unclear", confidence: 0.2}
→ Raise Flag #2 (unclear intent)
Response: "I'm not sure what you need. Can you be more specific?"

[Turn 3]
User: "Just help me!"
NLU: {intent: "general_question", confidence: 0.45}
→ Raise Flag #3 (confidence 0.45 < threshold 0.6)
Response: "I'm not quite sure I understood that. Could you rephrase?"

[Turn 4]
User: "whatever forget it"
NLU: {intent: "unclear", confidence: 0.2}
→ Raise Flag #4 (unclear intent)
Response: "I didn't quite understand..."

[Turn 5]
User: "this is useless"
NLU: {intent: "unclear", confidence: 0.1}
→ Raise Flag #5
State: escalation_flags = 5 → TRIGGER ESCALATION
Response: "I've been having trouble helping you. Let me connect
          you with a specialist who can better assist you."

[Session Ends — Escalated to Human]
```

---

## Component Responsibilities

### 1. NLU Module (`src/nlu/understanding.py`)
- **Input**: Raw user text + conversation context
- **Output**: `{intent, entities, confidence, reasoning}`
- **LLM**: Yes (Ollama llama3.1, `format: "json"`)
- **Decisions**: None — only extraction

### 2. State Manager (`src/state/manager.py`)
- **Input**: NLU results, tool results, agent responses
- **Output**: Updated in-memory session state
- **LLM**: No
- **Decisions**: None — only storage
- **Tracks**: `user_phone_number`, `escalation_flags`, `conversation_history`, `has_greeted`, `account_info`

### 3. Orchestrator (`src/orchestrator/engine.py`)
- **Input**: NLU result (with `original_input`)
- **Output**: `orchestration_result` dict containing `tool_result` + `rag_context`
- **LLM**: No
- **Decisions**: YES — all routing is rule-based Python:
  - intent → tool mapping
  - confidence threshold check
  - required parameter validation
  - first-contact greeting trigger
  - RAG query construction
  - error classification
  - escalation flag management

### 4. RAG Retriever (`src/rag/retriever.py`)
- **Input**: Query string
- **Output**: Formatted context string
- **LLM**: No (embedding model only — `nomic-embed-text`)
- **Decisions**: None — similarity search is mathematical
- **Sub-components**:
  - `Embedder`: text → 768-dim vector via Ollama API
  - `VectorStore`: ChromaDB add/query wrapper
  - `Retriever`: chunk documents, index, retrieve, format

### 5. Tool Registry (`src/tools/registry.py`)
- **Input**: Intent string, entities dict
- **Output**: Tool function reference + required param list
- **LLM**: No
- **Decisions**: None — static lookup table

### 6. T-Mobile Tools (`src/tools/tmobile_tools.py`)
- **Input**: Validated, normalized parameters
- **Output**: Structured result dict (or `{"error": "..."}`)
- **LLM**: No
- **Decisions**: None — deterministic CRUD operations
- **Note**: All phone numbers normalized before database lookups

### 7. Mock Database (`src/database/mock_db.py`)
- **Input**: Query/write parameters
- **Output**: Data records from `data.json`
- **LLM**: No
- **Decisions**: None — pure data access

### 8. NLG Module (`src/nlg/generation.py`)
- **Input**: `orchestration_result` (tool_result + rag_context + greeting flags) + conversation history
- **Output**: Natural language response string
- **LLM**: Yes (Ollama llama3.1)
- **Decisions**: None — only generation
- **Prompt structure**:
  1. System role + guidelines
  2. Recent conversation history (last 2 turns)
  3. Orchestration result (tool data, status)
  4. RAG context block (if retrieved)
  5. Greeting instruction (if first contact)

---

## Key Design Decisions

### Why Rule-Based Orchestration?
The LLM never decides which tool to call. That decision is a Python `dict` lookup.
This is intentional: for a system handling real customer accounts, deterministic
behavior is safer, auditable, and easier to debug than trusting an LLM to pick
the right operation.

### Why RAG Instead of Stuffing Knowledge into the System Prompt?
| Approach | Problem |
|----------|---------|
| Stuffing all knowledge into every prompt | Wastes tokens, slow, costs more |
| Fine-tuning the LLM on T-Mobile docs | Expensive, needs retraining when docs change |
| RAG | Only retrieves what's relevant, cheap, updatable by editing `.md` files |

RAG lets us keep the knowledge base separate from the model, update it without
retraining, and only pay for the tokens we actually need.

### Why ChromaDB?
- Runs 100% locally — no server, no API key, no cost
- Persists to disk so the index survives restarts
- Simple Python API
- Supports cosine similarity search natively
- Free and open source

### Why `nomic-embed-text` for Embeddings?
- Already running in Ollama — no new dependencies
- 768-dimensional embeddings — good balance of quality and speed
- Free to run locally
- Specifically trained to produce good semantic similarity scores

### Why RAG at the Orchestrator Layer (not NLU or NLG directly)?
The orchestrator is the right integration point because:
- It knows the intent (determines the right RAG query)
- It has the tool result (can combine both for NLG)
- NLG stays a pure "text generator" — it doesn't fetch anything
- NLU stays a pure "text parser" — it doesn't need external knowledge

### Why Separate NLU and NLG LLM Calls?
- NLU needs `format: "json"` — strict structured output
- NLG needs free-form generation — natural prose
- Different temperature settings may be optimal for each
- Can swap one LLM without touching the other

### Why In-Memory State?
Session-scoped memory is the right default for a customer service agent.
Customers expect the agent to remember context within a call but not across calls
(for privacy reasons). Adding persistence is easy if needed: serialize
`ConversationState` to JSON.

---

## Escalation Triggers

Flags are raised when:
1. NLU confidence < 0.6
2. Intent = `"unclear"`
3. Missing required parameters for a tool
4. Tool execution throws an exception
5. Tool returns `needs_clarification: true`
6. Tool returns `requires_escalation: true`

After **5 flags** → escalate to human specialist

---

## Intent → Tool Mapping

| Intent | Tool Called | Required Entities | RAG Used? |
|--------|------------|------------------|-----------|
| `check_data_usage` | `get_data_usage()` | `phone_number` | Yes (supplements) |
| `check_current_plan` | `get_current_plan()` | `phone_number` | Yes (supplements) |
| `change_plan` | `change_plan()` | `phone_number`, `plan_name` | Yes (supplements) |
| `add_line` | `add_line()` | `phone_number`, `new_phone_number` | Yes (supplements) |
| `remove_line` | `remove_line()` | `phone_number` | Yes (supplements) |
| `list_available_plans` | `list_available_plans()` | (none) | Yes (supplements) |
| `get_account_info` | `get_account_info()` | `phone_number` | Yes (supplements) |
| `general_question` | (none) | (none) | Yes (primary source) |
| `unclear` | (none — escalation flag) | — | No |

---

## Knowledge Base Structure

Documents live in `src/knowledge/` as Markdown files.
Each `##` section header becomes one retrievable chunk.

```
src/knowledge/
├── plans.md          9 chunks  — plan details, comparisons, hotspot, discounts
├── faq.md           13 chunks  — common customer questions and answers
├── troubleshooting.md 9 chunks  — slow data, dropped calls, hotspot, billing
└── policies.md      10 chunks  — overage, escalation, privacy, acceptable use

Total: 41 chunks indexed in ChromaDB
```

To add knowledge: create or edit any `.md` file, then delete
`src/rag/chroma_store/` and restart the agent to re-index.

---

## Extension Points

### Adding a New Tool-Based Intent
1. Add intent string to `valid_intents` in `src/nlu/understanding.py`
2. Add tool method in `src/tools/tmobile_tools.py`
3. Map intent → method in `src/tools/registry.py`
4. Define required params in `src/tools/registry.py`
5. RAG automatically enriches it — no RAG changes needed

### Adding to the Knowledge Base
1. Edit or create a `.md` file in `src/knowledge/`
2. Use `##` headers for each logical section
3. Delete `src/rag/chroma_store/` to clear the old index
4. Restart — the agent re-indexes on startup

### Swapping the LLM
- Change `ollama.model` in `config.yaml`
- NLU and NLG both read from the same config key
- Embedding model is separate: `rag.embedding_model`

### Adding Persistent State
Serialize `state.state` (a `ConversationState` dataclass) to JSON after each turn.
Deserialize on session resume.

### Adding Analytics
`state.get_state_summary()` already returns turn count, escalation flags,
tool calls, and context. Wire this to any logging backend.
