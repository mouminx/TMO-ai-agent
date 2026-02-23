"""
NLG (Natural Language Generation) Module
Uses Ollama LLM to generate natural, conversational responses from structured data.
"""

import json
import requests
from typing import Dict, Any, Optional


class NLGModule:
    """Natural Language Generation using Ollama"""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.1",
        temperature: float = 0.7
    ):
        """Initialize NLG module with Ollama connection"""
        self.base_url = base_url
        self.model = model
        self.temperature = temperature
        self.api_endpoint = f"{base_url}/api/generate"

    def _create_nlg_prompt(
        self,
        orchestration_result: Dict[str, Any],
        user_input: str,
        conversation_context: Optional[Dict] = None
    ) -> str:
        """Create the prompt for generating natural language response"""

        context_str = ""
        if conversation_context:
            recent_turns = conversation_context.get("recent_history", [])
            if recent_turns:
                context_str = "\n\nRecent conversation:\n"
                for turn in recent_turns[-2:]:  # Last 2 turns
                    context_str += f"User: {turn.get('user_input', '')}\n"
                    context_str += f"Agent: {turn.get('agent_response', '')}\n"

        # Check if we should include a personalized greeting
        greeting_instruction = ""
        if orchestration_result.get("should_greet") and orchestration_result.get("account_info"):
            account_info = orchestration_result["account_info"]
            greeting_instruction = f"""
IMPORTANT: This is the first time the customer has identified themselves in this conversation.
Start your response with a personalized greeting using their name: {account_info.get('account_holder', 'there')}

Then provide their account overview:
- Account ID: {account_info.get('account_id')}
- Total lines: {account_info.get('total_lines')}
- Lines on account: {', '.join([line['phone_number'] for line in account_info.get('lines', [])])}

Make this greeting warm and welcoming, then proceed with answering their specific question.
"""

        # Inject RAG context if available (comes from the knowledge base retriever)
        rag_section = ""
        rag_context = orchestration_result.get("rag_context", "")
        if rag_context:
            rag_section = f"""
Use the following T-Mobile knowledge base context to make your response accurate and complete:

{rag_context}
"""

        # Strip internal fields from the result before sending to LLM
        # (keeps the prompt clean — LLM doesn't need rag_context, account_info JSON blobs)
        result_for_llm = {
            k: v for k, v in orchestration_result.items()
            if k not in ("rag_context", "account_info")
        }

        prompt = f"""You are a helpful T-Mobile customer service agent. Your job is to respond to customers in a friendly, professional, and concise manner.

{context_str}

Current user input: "{user_input}"

System has processed this request and here's the result:
{json.dumps(result_for_llm, indent=2)}
{rag_section}
{greeting_instruction}

Your task: Generate a natural, conversational response to the user based on this information.

Guidelines:
- Be friendly and professional (T-Mobile brand voice)
- Be concise - 2-3 sentences max unless providing detailed information (but greeting can be longer)
- If this is a general question, answer it using the knowledge base context provided above
- If there's an error, be apologetic and helpful
- If asking for clarification, be specific about what you need
- If showing data/numbers, format them clearly
- Use natural language, not JSON or technical terms
- Do not mention "tool results", "system data", or "knowledge base" - speak naturally

Generate ONLY the response text, no JSON, no preamble."""

        return prompt

    def generate(
        self,
        orchestration_result: Dict[str, Any],
        user_input: str,
        conversation_context: Optional[Dict] = None
    ) -> str:
        """
        Generate natural language response

        Args:
            orchestration_result: Result from orchestrator
            user_input: Original user input
            conversation_context: Optional conversation context

        Returns:
            Natural language response string
        """

        # For escalation, return a standard message
        if orchestration_result.get("status") == "escalate_to_human":
            return ("I apologize, but I'm having difficulty resolving your issue. "
                   "Let me transfer you to a specialist who can provide better assistance. "
                   "Please hold while I connect you.")

        # For system errors, return fallback
        if orchestration_result.get("reason") == "nlu_failed":
            return ("I'm experiencing a technical issue right now. "
                   "Could you please try rephrasing your question?")

        prompt = self._create_nlg_prompt(orchestration_result, user_input, conversation_context)

        try:
            # Call Ollama API
            response = requests.post(
                self.api_endpoint,
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "temperature": self.temperature
                },
                timeout=30
            )

            if response.status_code != 200:
                return self._fallback_response(orchestration_result)

            result = response.json()
            llm_output = result.get("response", "").strip()

            return llm_output if llm_output else self._fallback_response(orchestration_result)

        except requests.exceptions.ConnectionError:
            return self._fallback_response(orchestration_result, "Connection error")
        except Exception as e:
            return self._fallback_response(orchestration_result, str(e))

    def _fallback_response(
        self,
        orchestration_result: Dict[str, Any],
        error: str = ""
    ) -> str:
        """Generate a fallback response when NLG fails"""

        status = orchestration_result.get("status")
        intent = orchestration_result.get("intent")

        # Template-based fallback responses
        if status == "success":
            tool_result = orchestration_result.get("tool_result", {})

            if intent == "check_data_usage":
                used = tool_result.get("used_gb", 0)
                limit = tool_result.get("limit_gb", 0)
                return f"You've used {used}GB out of {limit}GB this month."

            elif intent == "check_current_plan":
                plan = tool_result.get("plan_name", "your current plan")
                cost = tool_result.get("monthly_cost", 0)
                return f"You're currently on the {plan} plan at ${cost}/month."

            elif intent == "change_plan":
                new_plan = tool_result.get("new_plan", "new plan")
                return f"I've successfully changed your plan to {new_plan}."

            elif intent == "list_available_plans":
                plans = tool_result.get("available_plans", [])
                plan_names = [p["name"] for p in plans]
                return f"Available plans: {', '.join(plan_names)}."

            return "I've processed your request successfully."

        elif status == "needs_clarification":
            return orchestration_result.get("message", "Could you provide more details?")

        elif status == "error":
            return orchestration_result.get("message", "I encountered an error. Please try again.")

        return "I'm here to help! What would you like to know about your T-Mobile account?"
