"""
State Management Module
Maintains conversation state, context, and tracks escalation flags throughout the session.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional
from datetime import datetime


@dataclass
class ConversationTurn:
    """Represents a single turn in the conversation"""
    turn_number: int
    user_input: str
    nlu_result: Dict[str, Any]
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    tool_results: List[Dict[str, Any]] = field(default_factory=list)
    agent_response: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class ConversationState:
    """Complete state of the conversation and user context"""
    session_id: str
    conversation_history: List[ConversationTurn] = field(default_factory=list)
    current_turn: int = 0
    escalation_flags: int = 0

    # User context (persistent within session)
    user_phone_number: Optional[str] = None
    user_account_id: Optional[str] = None

    # Conversation context (things to remember)
    context: Dict[str, Any] = field(default_factory=dict)

    # Last NLU result (for current turn)
    last_nlu: Dict[str, Any] = field(default_factory=dict)

    # Last tool results (for current turn)
    last_tool_results: List[Dict[str, Any]] = field(default_factory=list)


class StateManager:
    """Manages conversation state and context"""

    def __init__(self, session_id: str, max_escalation_flags: int = 3):
        """Initialize state manager with a session ID"""
        self.state = ConversationState(session_id=session_id)
        self.max_escalation_flags = max_escalation_flags

    def start_new_turn(self, user_input: str) -> int:
        """Start a new conversation turn"""
        self.state.current_turn += 1
        # Clear last turn's temporary data
        self.state.last_nlu = {}
        self.state.last_tool_results = []
        return self.state.current_turn

    def update_nlu_result(self, nlu_result: Dict[str, Any]) -> None:
        """Store the NLU result for current turn"""
        self.state.last_nlu = nlu_result

        # Extract and store user phone number if present in entities
        if "entities" in nlu_result:
            phone = nlu_result["entities"].get("phone_number")
            if phone and not self.state.user_phone_number:
                self.state.user_phone_number = phone

    def add_tool_result(self, tool_name: str, tool_input: Dict[str, Any], tool_output: Any) -> None:
        """Add a tool execution result"""
        result = {
            "tool": tool_name,
            "input": tool_input,
            "output": tool_output,
            "timestamp": datetime.now().isoformat()
        }
        self.state.last_tool_results.append(result)

    def complete_turn(self, agent_response: str) -> None:
        """Complete the current turn and save to history"""
        turn = ConversationTurn(
            turn_number=self.state.current_turn,
            user_input=getattr(self, '_current_user_input', ''),
            nlu_result=self.state.last_nlu.copy(),
            tool_calls=[],  # Could track which tools were called
            tool_results=self.state.last_tool_results.copy(),
            agent_response=agent_response
        )
        self.state.conversation_history.append(turn)

    def raise_escalation_flag(self, reason: str = "") -> None:
        """Raise an escalation flag"""
        self.state.escalation_flags += 1
        self.state.context[f"escalation_flag_{self.state.escalation_flags}"] = {
            "reason": reason,
            "turn": self.state.current_turn,
            "timestamp": datetime.now().isoformat()
        }

    def should_escalate(self) -> bool:
        """Check if we should escalate to human"""
        return self.state.escalation_flags >= self.max_escalation_flags

    def update_context(self, key: str, value: Any) -> None:
        """Update conversation context"""
        self.state.context[key] = value

    def get_context(self, key: str, default: Any = None) -> Any:
        """Retrieve from conversation context"""
        return self.state.context.get(key, default)

    def get_recent_history(self, n: int = 3) -> List[ConversationTurn]:
        """Get the last N conversation turns"""
        return self.state.conversation_history[-n:] if self.state.conversation_history else []

    def get_state_summary(self) -> Dict[str, Any]:
        """Get a summary of current state for LLM context"""
        return {
            "session_id": self.state.session_id,
            "turn": self.state.current_turn,
            "user_phone": self.state.user_phone_number,
            "escalation_flags": self.state.escalation_flags,
            "context": self.state.context,
            "last_nlu": self.state.last_nlu,
            "recent_turns": len(self.get_recent_history())
        }

    def _set_current_user_input(self, user_input: str) -> None:
        """Internal: store current user input"""
        self._current_user_input = user_input
