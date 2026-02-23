"""
T-Mobile AI Agent - Main Application
Text-based customer service agent built from scratch without agentic frameworks.

Flow: User -> NLU -> State -> Orchestrator -> Tools + RAG -> State -> NLG -> Response

RAG is wired in at the Orchestrator level:
  - For every successful tool result, RAG retrieves supplementary context
  - For general_question intents, RAG is the primary answer source
  - Retrieved context is passed to NLG to ground responses in accurate knowledge
"""

import yaml
import uuid
import sys
from pathlib import Path

# Add src directory to path for imports
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import all modules
from database import MockDatabase
from nlu import NLUModule
from state import StateManager
from orchestrator import Orchestrator
from tools import ToolRegistry, TMobileTools
from nlg import NLGModule
from rag import RAGRetriever


class TMobileAgent:
    """Main T-Mobile AI Agent application"""

    def __init__(self, config_path: str = "config.yaml"):
        """Initialize the agent with all components"""

        # Load configuration (look in parent directory if not found)
        if not os.path.exists(config_path):
            parent_config = os.path.join(os.path.dirname(os.path.dirname(__file__)), config_path)
            if os.path.exists(parent_config):
                config_path = parent_config

        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)

        print(" Initializing T-Mobile AI Agent...\n")

        # Initialize database
        print("Loading database...")
        db_path = self.config["database"]["data_file"]
        # Handle path relative to config file location
        if not os.path.exists(db_path):
            # Try relative to config directory
            config_dir = os.path.dirname(os.path.abspath(config_path))
            alt_db_path = os.path.join(config_dir, db_path)
            if os.path.exists(alt_db_path):
                db_path = alt_db_path
        self.database = MockDatabase(db_path)

        # Initialize NLU
        print("Connecting to NLU (Ollama)...")
        ollama_config = self.config["ollama"]
        self.nlu = NLUModule(
            base_url=ollama_config["base_url"],
            model=ollama_config["model"]
        )

        # Check Ollama connection
        if not self.nlu.check_connection():
            print("[WARNING] Cannot connect to Ollama!")
            print("   Make sure Ollama is running: ollama serve")
            print("   And model is pulled: ollama pull llama3.1\n")
            sys.exit(1)

        # Initialize NLG
        print("Connecting to NLG (Ollama)...")
        self.nlg = NLGModule(
            base_url=ollama_config["base_url"],
            model=ollama_config["model"],
            temperature=ollama_config["temperature"]
        )

        # Initialize state manager
        session_id = str(uuid.uuid4())[:8]
        print(f"Creating session: {session_id}")
        agent_config = self.config["agent"]
        self.state = StateManager(
            session_id=session_id,
            max_escalation_flags=agent_config["max_escalation_flags"]
        )

        # Initialize tools
        print("Registering tools...")
        self.tmobile_tools = TMobileTools(self.database)
        self.tool_registry = ToolRegistry(self.tmobile_tools)

        # Initialize RAG retriever and index knowledge base
        rag_config = self.config.get("rag", {})
        self.rag = None
        if rag_config.get("enabled", True):
            print("Initializing RAG knowledge base...")
            try:
                # Resolve paths relative to config file location
                config_dir = os.path.dirname(os.path.abspath(config_path))
                persist_dir = os.path.join(config_dir, rag_config.get("persist_dir", "src/rag/chroma_store"))
                knowledge_dir = os.path.join(config_dir, rag_config.get("knowledge_dir", "src/knowledge"))

                self.rag = RAGRetriever(
                    ollama_base_url=ollama_config["base_url"],
                    persist_dir=persist_dir,
                    knowledge_dir=knowledge_dir
                )
                chunks = self.rag.index_knowledge_base()
                print(f"  RAG ready: {chunks} knowledge chunks indexed.")
            except Exception as e:
                print(f"  [WARNING] RAG unavailable: {e}. Continuing without RAG.")
                self.rag = None

        # Initialize orchestrator (with optional RAG)
        print("Starting orchestrator...")
        self.orchestrator = Orchestrator(
            tool_registry=self.tool_registry,
            state_manager=self.state,
            nlu_confidence_threshold=agent_config["nlu_confidence_threshold"],
            rag_retriever=self.rag
        )

        print("[OK] Agent ready!\n")
        print("=" * 60)
        print("T-MOBILE AI AGENT")
        print("=" * 60)
        print("I can help you with:")
        print("  • Check data usage")
        print("  • View current plan")
        print("  • Change plans")
        print("  • Add/remove phone lines")
        print("  • View available plans")
        print("  • Get account information")
        print("=" * 60)
        print("\nType 'quit' or 'exit' to end the session\n")

    def run(self):
        """Main conversation loop"""

        while True:
            try:
                # Get user input
                user_input = input("You: ").strip()

                if not user_input:
                    continue

                # Check for exit commands
                if user_input.lower() in ['quit', 'exit', 'bye']:
                    print("\nAgent: Thank you for contacting T-Mobile! Have a great day!")
                    break

                # Process the input through the pipeline
                response = self.process_input(user_input)

                # Display response
                print(f"\nAgent: {response}\n")

                # Check for escalation
                escalation = self.orchestrator.check_escalation()
                if escalation:
                    print(f"\n[ESCALATION] ESCALATION TRIGGERED")
                    print(f"Agent: {escalation['message']}\n")
                    print(f"[Session ended - {escalation['escalation_count']} flags raised]\n")
                    break

            except KeyboardInterrupt:
                print("\n\nAgent: Session interrupted. Goodbye!")
                break
            except Exception as e:
                print(f"\n[WARNING] Error: {e}")
                print("Agent: I encountered an unexpected error. Please try again.\n")

    def process_input(self, user_input: str) -> str:
        """
        Process user input through the complete pipeline

        Flow: Input -> NLU -> State -> Orchestrator -> Tools -> State -> NLG -> Response
        """

        # Start a new conversation turn
        turn_number = self.state.start_new_turn(user_input)
        self.state._set_current_user_input(user_input)

        # Step 1: NLU - Parse intent and entities
        print(f"  [Turn {turn_number}] Running NLU...")
        conversation_context = {
            "user_phone": self.state.state.user_phone_number,
            "recent_history": [
                {
                    "user_input": turn.user_input,
                    "agent_response": turn.agent_response
                }
                for turn in self.state.get_recent_history(2)
            ]
        }
        nlu_result = self.nlu.parse(user_input, conversation_context)
        # Attach original user input so orchestrator can pass it to RAG retriever
        nlu_result["original_input"] = user_input
        print(f"  [Turn {turn_number}] Intent: {nlu_result.get('intent')} (confidence: {nlu_result.get('confidence', 0):.2f})")

        # Step 2: Update state with NLU result
        self.state.update_nlu_result(nlu_result)

        # Step 3: Orchestrator - Decide and execute tools (RAG runs inside here)
        print(f"  [Turn {turn_number}] Orchestrating...")
        orchestration_result = self.orchestrator.process(nlu_result)
        print(f"  [Turn {turn_number}] Status: {orchestration_result.get('status')}")

        # Step 4: NLG - Generate natural response
        print(f"  [Turn {turn_number}] Generating response...")
        nlg_context = {
            "recent_history": [
                {
                    "user_input": turn.user_input,
                    "agent_response": turn.agent_response
                }
                for turn in self.state.get_recent_history(2)
            ]
        }
        response = self.nlg.generate(orchestration_result, user_input, nlg_context)

        # Step 5: Complete the turn
        self.state.complete_turn(response)

        return response

    def print_debug_state(self):
        """Print current state for debugging"""
        summary = self.state.get_state_summary()
        print("\n" + "=" * 60)
        print("STATE DEBUG")
        print("=" * 60)
        for key, value in summary.items():
            print(f"{key}: {value}")
        print("=" * 60 + "\n")


def main():
    """Entry point"""
    try:
        agent = TMobileAgent()
        agent.run()
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        print("Make sure you're running from the project root directory.")
    except Exception as e:
        print(f"FATAL ERROR: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
