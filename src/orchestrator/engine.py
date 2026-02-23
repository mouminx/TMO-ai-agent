"""
Orchestrator Engine
Rule-based decision engine that routes intents to tools and manages execution flow.

RAG Integration:
    The orchestrator retrieves relevant knowledge base context after every
    interaction and passes it to the NLG module. This means:
    - Tool-based responses are enriched with policy/FAQ context
    - general_question intents are answered entirely via RAG (no tool needed)
    - NLG always has the best available context to generate accurate responses
"""

from typing import Dict, Any, List, Optional
from tools import ToolRegistry
from state import StateManager


class Orchestrator:
    """Rule-based orchestrator for intent-to-tool routing"""

    def __init__(
        self,
        tool_registry: ToolRegistry,
        state_manager: StateManager,
        nlu_confidence_threshold: float = 0.6,
        rag_retriever=None  # Optional RAGRetriever instance
    ):
        """Initialize orchestrator"""
        self.tools = tool_registry
        self.state = state_manager
        self.confidence_threshold = nlu_confidence_threshold
        self.rag = rag_retriever  # Will be None if RAG is unavailable

    def process(self, nlu_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process NLU result and execute appropriate tools

        Args:
            nlu_result: Output from NLU module

        Returns:
            Orchestration result with tool outputs and any flags
        """
        intent = nlu_result.get("intent")
        entities = nlu_result.get("entities", {})
        confidence = nlu_result.get("confidence", 0.0)

        # Check for errors from NLU
        if "error" in nlu_result:
            return self._handle_nlu_error(nlu_result)

        # Check confidence threshold
        if confidence < self.confidence_threshold:
            self.state.raise_escalation_flag(f"Low NLU confidence: {confidence}")
            return {
                "status": "needs_clarification",
                "reason": "low_confidence",
                "intent": intent,
                "confidence": confidence,
                "message": "I'm not quite sure I understood that. Could you rephrase?"
            }

        # Handle unclear intent
        if intent == "unclear":
            self.state.raise_escalation_flag("Unclear intent")
            return {
                "status": "needs_clarification",
                "reason": "unclear_intent",
                "message": "I didn't quite understand what you need. Could you please clarify?"
            }

        # Handle general questions via RAG (no tool execution needed)
        if intent == "general_question":
            rag_context = self._retrieve_rag_context(nlu_result.get("original_input", ""))
            return {
                "status": "general_question",
                "intent": intent,
                "entities": entities,
                "rag_context": rag_context,
                "message": "This is a general question answered via knowledge base."
            }

        # Check if we have a tool for this intent
        tool_func = self.tools.get_tool_for_intent(intent)
        if not tool_func:
            return {
                "status": "error",
                "message": f"No handler found for intent: {intent}"
            }

        # Check for required parameters
        has_params, missing = self.tools.has_required_params(intent, entities)
        if not has_params:
            self.state.raise_escalation_flag(f"Missing parameters: {missing}")
            return {
                "status": "needs_clarification",
                "reason": "missing_parameters",
                "intent": intent,
                "missing_params": missing,
                "message": f"I need some more information: {', '.join(missing)}"
            }

        # Execute the tool
        return self._execute_tool(intent, tool_func, entities)

    def _execute_tool(
        self,
        intent: str,
        tool_func: callable,
        entities: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a tool and handle its result"""

        try:
            # Map entities to tool parameters
            tool_params = self._map_entities_to_params(intent, entities)

            # Call the tool
            result = tool_func(**tool_params)

            # Store in state
            self.state.add_tool_result(
                tool_name=tool_func.__name__,
                tool_input=tool_params,
                tool_output=result
            )

            # Check for errors in tool result
            if "error" in result:
                return self._handle_tool_error(intent, result)

            # Check for special flags
            if result.get("needs_clarification"):
                self.state.raise_escalation_flag("Tool needs clarification")
                return {
                    "status": "needs_clarification",
                    "reason": "tool_error",
                    "intent": intent,
                    "tool_result": result,
                    "message": result.get("error", "I need more information to help you.")
                }

            if result.get("requires_escalation"):
                self.state.raise_escalation_flag("Tool requires escalation")
                return {
                    "status": "requires_escalation",
                    "intent": intent,
                    "tool_result": result,
                    "message": result.get("error", "This requires speaking with a specialist.")
                }

            # Check if this is a new phone number - if so, fetch account info and greet
            phone_number = entities.get("phone_number") or tool_params.get("account_phone")
            account_info = None
            should_greet = False

            # Check if we've already greeted the user (use context to track)
            has_greeted = self.state.get_context("has_greeted", False)

            if phone_number and not has_greeted:
                # First time seeing a phone number - fetch account info
                try:
                    # Get account info
                    get_account_info = self.tools.tools.get_account_info
                    account_info = get_account_info(phone_number)

                    if account_info and "error" not in account_info:
                        should_greet = True
                        # Mark that we've greeted the user
                        self.state.update_context("has_greeted", True)
                        # Store account info in state for context
                        self.state.update_context("account_info", account_info)
                        self.state.update_context("account_holder", account_info.get("account_holder"))
                except Exception:
                    pass  # If account fetch fails, continue without greeting

            # Retrieve RAG context to enrich NLG response
            rag_query = f"{intent} {' '.join(str(v) for v in entities.values())}"
            rag_context = self._retrieve_rag_context(rag_query)

            # Success!
            return {
                "status": "success",
                "intent": intent,
                "tool_result": result,
                "account_info": account_info,  # Include account info if fetched
                "should_greet": should_greet,   # Flag for NLG to include greeting
                "rag_context": rag_context,      # Knowledge base context for NLG
                "message": "Tool executed successfully"
            }

        except Exception as e:
            self.state.raise_escalation_flag(f"Tool execution error: {str(e)}")
            return {
                "status": "error",
                "intent": intent,
                "error": str(e),
                "message": "An error occurred while processing your request."
            }

    def _map_entities_to_params(self, intent: str, entities: Dict[str, Any]) -> Dict[str, Any]:
        """Map entities to tool function parameters"""

        # Special case mappings for specific intents
        if intent == "add_line":
            # add_line needs: account_phone, new_phone_number, plan_name
            return {
                "account_phone": entities.get("phone_number"),
                "new_phone_number": entities.get("new_phone_number"),
                "plan_name": entities.get("plan_name", "Essentials")
            }

        # Default mapping: pass entities as-is
        return entities

    def _handle_nlu_error(self, nlu_result: Dict[str, Any]) -> Dict[str, Any]:
        """Handle errors from NLU module"""
        self.state.raise_escalation_flag(f"NLU error: {nlu_result.get('error')}")
        return {
            "status": "error",
            "reason": "nlu_failed",
            "error": nlu_result.get("error"),
            "message": "I'm having trouble understanding right now. Please try again."
        }

    def _handle_tool_error(self, intent: str, tool_result: Dict[str, Any]) -> Dict[str, Any]:
        """Handle errors returned by tools"""
        error_msg = tool_result.get("error", "Unknown error")

        # Some errors are clarifications, not true errors
        if tool_result.get("needs_clarification"):
            self.state.raise_escalation_flag("Needs clarification")
        else:
            self.state.raise_escalation_flag(f"Tool error: {error_msg}")

        return {
            "status": "error",
            "intent": intent,
            "tool_result": tool_result,
            "message": error_msg
        }

    def _retrieve_rag_context(self, query: str) -> str:
        """
        Query the RAG knowledge base and return formatted context string.
        Returns empty string if RAG is unavailable or no relevant results found.

        Args:
            query: The search query (user input or intent+entities)

        Returns:
            Formatted context string ready to inject into NLG prompt
        """
        if not self.rag or not query:
            return ""
        try:
            results = self.rag.retrieve(query, n_results=3)
            return self.rag.format_context(results)
        except Exception:
            return ""

    def check_escalation(self) -> Optional[Dict[str, Any]]:
        """Check if conversation should be escalated"""
        if self.state.should_escalate():
            return {
                "status": "escalate_to_human",
                "escalation_count": self.state.state.escalation_flags,
                "message": "I've been having trouble helping you. Let me connect you with a specialist who can better assist you."
            }
        return None
