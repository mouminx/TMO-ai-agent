# Quick Start Guide

## Installation (5 minutes)

### 1. Install Ollama

**Windows:**
- Download from: https://ollama.com/download
- Run installer
- Ollama will start automatically

**Verify installation:**
```bash
ollama --version
```

### 2. Pull the LLM Model

```bash
ollama pull llama3.1
```

This downloads ~4.7GB. Wait for it to complete.

**Verify:**
```bash
ollama list
# Should show llama3.1
```

### 3. Install Python Dependencies

```bash
pip install -r requirements.txt
```

## Running the Agent

### Start Ollama (if not running)

```bash
ollama serve
```

### Run the Agent

```bash
cd src
python main.py
```

You should see:
```
🤖 Initializing T-Mobile AI Agent...
📊 Loading database...
🧠 Connecting to NLU (Ollama)...
💬 Connecting to NLG (Ollama)...
✅ Agent ready!
```

## Try These Examples

### Example 1: Check Data Usage
```
You: What's my data usage for 555-0101?

Agent: You've used 15.5GB out of your 50GB limit this month.
       That's 31% of your data. You have 34.5GB remaining.
```

### Example 2: Check Current Plan
```
You: What plan is 555-0102 on?

Agent: Phone number 555-0102 is currently on the Magenta MAX plan
       at $85 per month. This includes 100GB of premium data,
       Netflix Standard, and 40GB mobile hotspot.
```

### Example 3: Change Plan
```
You: I want to switch 555-0101 to Essentials

Agent: I've successfully changed your plan from Magenta to Essentials.
       Your new monthly cost is $60 (saving you $10/month). Your new
       plan includes 30GB of high-speed data.
```

### Example 4: List Available Plans
```
You: What plans do you have?

Agent: We have three great plans available:

       1. Essentials - $60/month with 30GB data
       2. Magenta - $70/month with 50GB data and Netflix Basic
       3. Magenta MAX - $85/month with 100GB data and Netflix Standard

       Which one interests you?
```

### Example 5: Add a Line
```
You: I want to add a new line to my account. My number is 555-0101

Agent: Sure! What phone number would you like for the new line?

You: 555-0999 on the Magenta plan

Agent: Perfect! I've added phone number 555-0999 to your account on
       the Magenta plan. Your additional monthly cost will be $70.
```

## Test Phone Numbers

Use these in your queries:

| Phone Number | Account | Current Plan | Data Used |
|--------------|---------|-------------|-----------|
| 555-0101     | ACC001  | Magenta     | 15.5/50 GB |
| 555-0102     | ACC001  | Magenta MAX | 78.2/100 GB |
| 555-0201     | ACC002  | Essentials  | 8.1/30 GB |

## Understanding the Output

When you make a request, you'll see debug output:

```
You: Check data for 555-0101

  [Turn 1] Running NLU...
  [Turn 1] Intent: check_data_usage (confidence: 0.92)
  [Turn 1] Orchestrating...
  [Turn 1] Status: success
  [Turn 1] Generating response...

Agent: [Natural language response]
```

This shows the flow:
1. NLU extracts intent
2. Orchestrator executes tools
3. NLG generates response

## Troubleshooting

### "Cannot connect to Ollama"

**Solution:**
```bash
# Check if Ollama is running
ollama list

# If not, start it
ollama serve
```

### "Model not found"

**Solution:**
```bash
ollama pull llama3.1
ollama list  # Verify it's there
```

### "Import errors"

**Solution:** Make sure you're in the `src` directory
```bash
cd src
python main.py
```

### Response is too slow

**Cause:** Ollama is running on CPU

**Solutions:**
- First run is always slower (model loading)
- Subsequent responses are faster
- Use smaller model: `ollama pull llama3.1:7b`
- Or use GPU-accelerated Ollama if you have CUDA

### Agent seems confused

**This is expected!** The agent will:
1. Ask for clarification (Flag #1)
2. Try to understand again (Flag #2)
3. Escalate to human after 3 flags

This is a feature, not a bug.

## Testing Escalation

Try being vague 3 times:

```
You: I want to change something
Agent: I didn't quite understand. Could you clarify?

You: You know, the thing
Agent: I'm not sure what you need. Can you be more specific?

You: Just help me!
Agent: I've been having trouble helping you. Let me connect you
       with a specialist...

🚨 ESCALATION TRIGGERED 🚨
[Session ended - 3 flags raised]
```

## Next Steps

### Learn the Architecture
Read `ARCHITECTURE.md` to understand how it all works.

### Modify the Database
Edit `src/database/data.json` to add your own test data.

### Add New Intents
Follow the guide in `README.md` → "Extending the Agent"

### Experiment
Try different queries and see how the agent responds!

## Getting Help

### Check Logs
The agent prints debug output for each turn. Look for:
- Intent extracted by NLU
- Confidence score
- Status from orchestrator

### Debug State
Add this to `main.py` after any turn:
```python
agent.print_debug_state()
```

### Read the Code
Each module has docstrings explaining what it does:
- `src/nlu/understanding.py` - How NLU works
- `src/orchestrator/engine.py` - Orchestration logic
- `src/tools/tmobile_tools.py` - Available tools

## Have Fun!

You now have a working AI agent built from scratch. Experiment, break things, learn!

🚀 Happy coding!
