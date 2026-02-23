"""
Tool Registry
Maps intents to tool functions for the rule-based orchestrator.
"""

from typing import Dict, Callable, Any
from .tmobile_tools import TMobileTools


class ToolRegistry:
    """Registry that maps intents to tool functions"""

    def __init__(self, tmobile_tools: TMobileTools):
        """Initialize with tool instances"""
        self.tools = tmobile_tools

        # Map intents to tool methods
        self.intent_to_tool: Dict[str, Callable] = {
            "check_data_usage": self.tools.get_data_usage,
            "check_current_plan": self.tools.get_current_plan,
            "change_plan": self.tools.change_plan,
            "add_line": self.tools.add_line,
            "remove_line": self.tools.remove_line,
            "list_available_plans": self.tools.list_available_plans,
            "get_account_info": self.tools.get_account_info,
        }

        # Define required parameters for each intent
        self.intent_required_params: Dict[str, list] = {
            "check_data_usage": ["phone_number"],
            "check_current_plan": ["phone_number"],
            "change_plan": ["phone_number", "plan_name"],
            "add_line": ["phone_number", "new_phone_number"],  # phone_number = account phone
            "remove_line": ["phone_number"],
            "list_available_plans": [],
            "get_account_info": ["phone_number"],
        }

    def get_tool_for_intent(self, intent: str) -> Callable:
        """Get the tool function for an intent"""
        return self.intent_to_tool.get(intent)

    def get_required_params(self, intent: str) -> list:
        """Get required parameters for an intent"""
        return self.intent_required_params.get(intent, [])

    def has_required_params(self, intent: str, entities: Dict[str, Any]) -> tuple[bool, list]:
        """
        Check if all required parameters are present in entities

        Returns:
            (has_all, missing_params)
        """
        required = self.get_required_params(intent)
        missing = [param for param in required if param not in entities or not entities[param]]
        return len(missing) == 0, missing
