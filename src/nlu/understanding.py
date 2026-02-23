"""
NLU (Natural Language Understanding) Module
Uses Ollama LLM to parse user input into structured intent and entities.
"""

import json
import requests
from typing import Dict, Any, Optional


class NLUModule:
    """Natural Language Understanding using Ollama"""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama3.1"):
        """Initialize NLU module with Ollama connection"""
        self.base_url = base_url
        self.model = model
        self.api_endpoint = f"{base_url}/api/generate"

        # Define valid intents for T-Mobile agent
        self.valid_intents = [
            "check_data_usage",
            "check_current_plan",
            "change_plan",
            "add_line",
            "remove_line",
            "list_available_plans",
            "get_account_info",
            "general_question",
            "unclear"
        ]

    def _create_nlu_prompt(self, user_input: str, conversation_context: Optional[Dict] = None) -> str:
        """Create the prompt for NLU extraction"""
        context_str = ""
        if conversation_context:
            context_str = f"\n\nConversation context:\n{json.dumps(conversation_context, indent=2)}"

        prompt = f"""You are a natural language understanding system for a T-Mobile customer service agent.

Your task: Parse the user's input and extract:
1. **intent**: What the user wants to do
2. **entities**: Important information like phone numbers, plan names, time periods
3. **confidence**: How confident you are (0.0 to 1.0)

Valid intents:
- check_data_usage: User wants to know their data usage
- check_current_plan: User wants to know their current plan
- change_plan: User wants to change their plan
- add_line: User wants to add a new phone line
- remove_line: User wants to remove a phone line
- list_available_plans: User wants to see available plans
- get_account_info: User wants account information
- general_question: General question about T-Mobile services
- unclear: Cannot determine intent clearly

Entities to extract (when present):
- phone_number: Any phone number mentioned (format: "555-0101")
- plan_name: Plan name like "Magenta", "Magenta MAX", "Essentials"
- period: Time period like "current_month", "last_month", "this_month"
- line_count: Number of lines to add/remove

{context_str}

User input: "{user_input}"

Respond ONLY with valid JSON in this exact format:
{{
  "intent": "<intent_name>",
  "entities": {{
    "phone_number": "<value or null>",
    "plan_name": "<value or null>",
    "period": "<value or null>"
  }},
  "confidence": <0.0 to 1.0>,
  "reasoning": "<brief explanation>"
}}"""
        return prompt

    def parse(self, user_input: str, conversation_context: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Parse user input into structured intent and entities

        Args:
            user_input: Raw text from user
            conversation_context: Optional context from previous turns

        Returns:
            Dictionary with intent, entities, confidence, and reasoning
        """
        prompt = self._create_nlu_prompt(user_input, conversation_context)

        try:
            # Call Ollama API
            response = requests.post(
                self.api_endpoint,
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json"  # Request JSON output
                },
                timeout=30
            )

            if response.status_code != 200:
                return self._fallback_response(user_input, f"API error: {response.status_code}")

            result = response.json()
            llm_output = result.get("response", "")

            # Parse JSON response
            nlu_result = json.loads(llm_output)

            # Validate and clean entities (remove null values)
            if "entities" in nlu_result:
                nlu_result["entities"] = {
                    k: v for k, v in nlu_result["entities"].items() if v is not None
                }

            # Validate intent
            if nlu_result.get("intent") not in self.valid_intents:
                nlu_result["intent"] = "unclear"
                nlu_result["confidence"] = 0.3

            return nlu_result

        except requests.exceptions.ConnectionError:
            return self._fallback_response(user_input, "Cannot connect to Ollama. Is it running?")
        except json.JSONDecodeError:
            return self._fallback_response(user_input, "Failed to parse LLM response")
        except Exception as e:
            return self._fallback_response(user_input, f"Error: {str(e)}")

    def _fallback_response(self, user_input: str, error_msg: str) -> Dict[str, Any]:
        """Return a fallback response when NLU fails"""
        return {
            "intent": "unclear",
            "entities": {},
            "confidence": 0.0,
            "reasoning": f"NLU failed: {error_msg}",
            "error": error_msg
        }

    def check_connection(self) -> bool:
        """Check if Ollama is running and accessible"""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            return response.status_code == 200
        except:
            return False
