# T-Mobile AI Agent

A text-based AI customer service agent built from scratch **without** using agentic frameworks. This project demonstrates a clean, modular architecture for building conversational AI agents — including a full **RAG (Retrieval-Augmented Generation)** pipeline.

## Architecture

The agent follows this conceptual flow:

```
User Input (text)
    ↓
[NLU Module] ← Ollama LLM
    ↓
Structured State (intent + entities)
    ↓
[Rule-Based Orchestrator]
    ↓                    ↓
[Tools]              [RAG Retriever]  ← ChromaDB + nomic-embed-text
 Database ops         Knowledge base
    ↓                    ↓
      Updated State (tool result + retrieved context)
              ↓
        [NLG Module] ← Ollama LLM
              ↓
        Response (text)
```

### Components

1. **NLU (Natural Language Understanding)** - `src/nlu/`
   - Parses user input into structured intent and entities using Ollama
   - Outputs JSON: `{intent, entities, confidence, reasoning}`

2. **State Manager** - `src/state/`
   - Maintains conversation state, context, and history
   - Tracks escalation flags (5 strikes → human escalation)
   - Stores user context and account info across the session

3. **Orchestrator** - `src/orchestrator/`
   - Rule-based decision engine (not LLM-controlled)
   - Routes intents to appropriate tools
   - Calls RAG retriever on every turn to enrich NLG context
   - Handles errors and escalation logic

4. **Tools** - `src/tools/`
   - T-Mobile specific operations (check data, change plan, etc.)
   - Phone number normalization (works with any format: `5550101`, `555-0101`, etc.)
   - Interacts with mock database
   - Returns structured results

5. **RAG (Retrieval-Augmented Generation)** - `src/rag/`
   - Embeds and indexes T-Mobile knowledge base documents at startup
   - On every request, retrieves the most semantically relevant chunks
   - Injects retrieved context into the NLG prompt for accurate, grounded responses
   - Handles `general_question` intents entirely via knowledge base

6. **Knowledge Base** - `src/knowledge/`
   - Markdown documents covering plans, FAQs, troubleshooting, and policies
   - Easy to extend: add a new `.md` file and restart to index it

7. **Mock Database** - `src/database/`
   - Simulates T-Mobile backend
   - Customer accounts, phone lines, plans, data usage
   - JSON-based storage

6. **NLG (Natural Language Generation)** - `src/nlg/`
   - Converts tool results into natural language using Ollama
   - Maintains T-Mobile brand voice
   - Handles errors gracefully

## 📋 Prerequisites

1. **Python 3.10+**
2. **Ollama** - Local LLM runtime
   - Download from: https://ollama.com/download
   - Install and run: `ollama serve`
   - Pull model: `ollama pull llama3.1`

## 🚀 Installation

1. **Clone/navigate to the project**:
   ```bash
   cd agent-practice
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Verify Ollama is running**:
   ```bash
   ollama --version
   ollama list  # Should show llama3.1
   ```

## ▶️ Usage

Run the agent:
```bash
cd src
python main.py
```

### Example Interaction

```
You: What's my data usage for 555-0101?
Agent: You've used 15.5GB out of your 50GB limit this month (31% used).
       You have 34.5GB remaining.

You: What plan am I on?
Agent: You're currently on the Magenta plan at $70/month, which includes
       50GB of premium data and Netflix Basic.

You: I want to upgrade to Magenta MAX
Agent: Great choice! I've upgraded your plan to Magenta MAX. Your new rate
       is $85/month (+$15 from your previous plan). You now have 100GB of
       premium data, Netflix Standard, and 40GB mobile hotspot included.
```

## 🎯 Features

### Core Capabilities
- ✅ Check data usage (current/last month)
- ✅ View current plan details
- ✅ Change plans
- ✅ Add new phone lines
- ✅ Remove phone lines
- ✅ List available plans
- ✅ Get account information

### Agent Features
- 🧠 **Context awareness**: Remembers information within session
- 🚩 **Escalation logic**: Automatically escalates after 3 confusion flags
- 📊 **Confidence checking**: Asks for clarification when uncertain
- 💾 **Session state**: Maintains conversation history
- 🔒 **Rule-based orchestration**: Deterministic tool calling (no LLM decides)

## 📁 Project Structure

```
agent-practice/
├── src/
│   ├── main.py                  # Entry point and agent orchestration
│   ├── nlu/
│   │   └── understanding.py     # NLU (Ollama) - extracts intent + entities
│   ├── state/
│   │   └── manager.py           # Session state, history, escalation tracking
│   ├── orchestrator/
│   │   └── engine.py            # Rule-based orchestrator + RAG integration
│   ├── tools/
│   │   ├── registry.py          # Intent-to-tool mapping
│   │   ├── tmobile_tools.py     # T-Mobile operations (data, plans, lines)
│   │   └── phone_utils.py       # Phone number normalization
│   ├── rag/                     # RAG pipeline
│   │   ├── embedder.py          # Text → vector via Ollama nomic-embed-text
│   │   ├── vector_store.py      # ChromaDB wrapper for semantic search
│   │   └── retriever.py         # Index knowledge base + retrieve context
│   ├── knowledge/               # T-Mobile knowledge base (Markdown)
│   │   ├── plans.md             # Plan details, comparisons, policies
│   │   ├── faq.md               # Frequently asked questions
│   │   ├── troubleshooting.md   # Issue resolution guides
│   │   └── policies.md          # Customer policies and commitments
│   ├── nlg/
│   │   └── generation.py        # NLG (Ollama) - generates grounded responses
│   └── database/
│       ├── mock_db.py           # Database interface
│       └── data.json            # Mock T-Mobile customer data
├── config.yaml                  # All configuration (Ollama, RAG, agent)
├── requirements.txt             # Python dependencies
├── CLAUDE.md                    # Project context for Claude Code
└── README.md                    # This file
```

## ⚙️ Configuration

Edit `config.yaml` to customize:

```yaml
ollama:
  base_url: "http://localhost:11434"
  model: "llama3.1"
  temperature: 0.7

agent:
  max_escalation_flags: 5        # Escalate after N flags
  nlu_confidence_threshold: 0.6  # Minimum confidence to proceed

rag:
  enabled: true
  persist_dir: "src/rag/chroma_store"  # ChromaDB on-disk storage
  knowledge_dir: "src/knowledge"        # Markdown knowledge base files
  embedding_model: "nomic-embed-text"   # Ollama embedding model
  n_results: 3                          # Chunks to retrieve per query
  relevance_threshold: 0.7              # Cosine distance cutoff
```

To **disable RAG**: set `rag.enabled: false` in `config.yaml`.

To **re-index the knowledge base** after editing `.md` files, delete the `src/rag/chroma_store/` directory and restart the agent.

## 🧪 Test Data

The mock database (`src/database/data.json`) includes:

**Accounts:**
- `ACC001` - John Smith (555-0101, 555-0102)
- `ACC002` - Sarah Johnson (555-0201)

**Plans:**
- Essentials: $60/month, 30GB
- Magenta: $70/month, 50GB
- Magenta MAX: $85/month, 100GB

Try these phone numbers in your queries!

## 🔍 How It Works

### 1. NLU Phase
User says: *"How much data have I used?"*

NLU extracts:
```json
{
  "intent": "check_data_usage",
  "entities": {"period": "current_month"},
  "confidence": 0.85
}
```

### 2. Orchestration Phase
Orchestrator sees `intent: check_data_usage`

Rule: `if intent == "check_data_usage" → call get_data_usage()`

But wait! Missing required param: `phone_number`

Action: Raise escalation flag, ask for clarification

### 3. NLG Phase
Converts structured output to natural language:
```
"I'd be happy to check your data usage! Which phone number would you like me to check?"
```

## 🚩 Escalation System

The agent tracks confusion/errors:
- Low NLU confidence
- Missing required information
- Tool execution failures
- Repeated clarification requests

After **3 flags**, the agent escalates:
```
"I've been having trouble helping you. Let me connect you with a
specialist who can better assist you."
```

## 🛠️ Extending the Agent

### Add a New Intent

1. **Add to NLU valid intents** (`src/nlu/understanding.py`):
   ```python
   self.valid_intents = [
       ...,
       "check_bill"
   ]
   ```

2. **Create tool function** (`src/tools/tmobile_tools.py`):
   ```python
   def get_bill(self, phone_number: str) -> Dict[str, Any]:
       # Implementation
   ```

3. **Register in tool registry** (`src/tools/registry.py`):
   ```python
   self.intent_to_tool = {
       ...,
       "check_bill": self.tools.get_bill
   }
   ```

4. **Add required params**:
   ```python
   self.intent_required_params = {
       ...,
       "check_bill": ["phone_number"]
   }
   ```

Done! The orchestrator will automatically route `check_bill` intent to your tool.

## 🐛 Troubleshooting

### "Cannot connect to Ollama"
- Ensure Ollama is running: `ollama serve`
- Check it's on port 11434: `curl http://localhost:11434/api/tags`

### "Model not found"
- Pull the model: `ollama pull llama3.1`
- Verify: `ollama list`

### Import errors
- Make sure you're in the `src/` directory when running
- Or run from root: `python -m src.main`

## 📚 Design Principles

1. **Modularity**: Each component has a single responsibility
2. **Transparency**: Rule-based orchestration (no black box LLM decisions)
3. **Safety**: Deterministic tool calling for sensitive operations
4. **Extensibility**: Easy to add new intents and tools
5. **State Management**: Full conversation context and history
6. **Graceful Degradation**: Escalation when uncertain

## 🔮 Future Enhancements

- [ ] Multi-turn slot filling (collect missing params over multiple turns)
- [ ] Persistent state (save session to disk)
- [ ] Web interface (Flask/FastAPI)
- [ ] Voice integration
- [ ] Multi-language support
- [ ] Analytics dashboard
- [ ] A/B testing framework
- [ ] Human-in-the-loop for escalations

## 📄 License

MIT License - feel free to use this as a learning resource or foundation for your own agents!

---

**Built without agentic frameworks to demonstrate clean agent architecture** 🏗️
