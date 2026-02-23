"""
T-Mobile Specific Tools
Contains all the operations the agent can perform on the mock database.
"""

from typing import Dict, Any, List, Optional
from database import MockDatabase
from .phone_utils import normalize_phone_number, is_valid_phone_number


class TMobileTools:
    """T-Mobile specific tools for the agent"""

    def __init__(self, database: MockDatabase):
        """Initialize with a database instance"""
        self.db = database

    def get_data_usage(self, phone_number: str, period: str = "current_month") -> Dict[str, Any]:
        """
        Get data usage for a phone number

        Args:
            phone_number: Phone number to check (any format: 5550101, 555-0101, etc.)
            period: "current_month" or "last_month"

        Returns:
            Data usage information or error
        """
        # Validate inputs
        if not phone_number:
            return {"error": "Phone number is required"}

        # Normalize phone number format
        phone_number = normalize_phone_number(phone_number)

        # Normalize period
        period_map = {
            "current_month": "current_month",
            "this_month": "current_month",
            "last_month": "last_month",
            "previous_month": "last_month"
        }
        period = period_map.get(period.lower(), "current_month")

        usage = self.db.get_data_usage(phone_number, period)
        if not usage:
            return {
                "error": f"No data usage found for {phone_number}",
                "needs_clarification": True
            }

        return {
            "phone_number": phone_number,
            "period": usage["period"],
            "used_gb": usage["used_gb"],
            "limit_gb": usage["limit_gb"],
            "remaining_gb": usage["limit_gb"] - usage["used_gb"],
            "percentage_used": round((usage["used_gb"] / usage["limit_gb"]) * 100, 1)
        }

    def get_current_plan(self, phone_number: str) -> Dict[str, Any]:
        """
        Get current plan for a phone number

        Args:
            phone_number: Phone number to check (any format)

        Returns:
            Current plan information or error
        """
        if not phone_number:
            return {"error": "Phone number is required"}

        # Normalize phone number format
        phone_number = normalize_phone_number(phone_number)

        line = self.db.get_phone_line(phone_number)
        if not line:
            return {
                "error": f"Phone number {phone_number} not found",
                "needs_clarification": True
            }

        plan = self.db.get_current_plan(phone_number)
        if not plan:
            return {"error": "Plan information not available"}

        return {
            "phone_number": phone_number,
            "plan_name": plan["name"],
            "monthly_cost": line["monthly_cost"],
            "data_limit_gb": plan["data_limit_gb"],
            "features": plan["features"]
        }

    def list_available_plans(self) -> Dict[str, Any]:
        """
        List all available T-Mobile plans

        Returns:
            List of available plans with details
        """
        plans = self.db.get_available_plans()
        return {
            "available_plans": [
                {
                    "name": plan["name"],
                    "monthly_cost": plan["monthly_cost"],
                    "data_limit_gb": plan["data_limit_gb"],
                    "features": plan["features"]
                }
                for plan in plans.values()
            ]
        }

    def change_plan(self, phone_number: str, new_plan_name: str) -> Dict[str, Any]:
        """
        Change the plan for a phone number

        Args:
            phone_number: Phone number to update (any format)
            new_plan_name: New plan name (e.g., "Magenta MAX")

        Returns:
            Success/failure information
        """
        if not phone_number or not new_plan_name:
            return {"error": "Phone number and plan name are required"}

        # Normalize phone number format
        phone_number = normalize_phone_number(phone_number)

        # Check if plan exists
        plans = self.db.get_available_plans()
        if new_plan_name not in plans:
            return {
                "error": f"Plan '{new_plan_name}' not found",
                "available_plans": list(plans.keys()),
                "needs_clarification": True
            }

        # Get current plan for comparison
        current = self.db.get_current_plan(phone_number)
        if not current:
            return {"error": f"Phone number {phone_number} not found"}

        # Don't allow changing to same plan
        if current["name"] == new_plan_name:
            return {
                "error": f"Phone {phone_number} is already on {new_plan_name}",
                "no_action_needed": True
            }

        # Perform the change
        success = self.db.change_plan(phone_number, new_plan_name)
        if not success:
            return {"error": "Failed to change plan"}

        new_plan = plans[new_plan_name]
        return {
            "success": True,
            "phone_number": phone_number,
            "old_plan": current["name"],
            "new_plan": new_plan_name,
            "old_cost": current["monthly_cost"],
            "new_cost": new_plan["monthly_cost"],
            "cost_difference": new_plan["monthly_cost"] - current["monthly_cost"]
        }

    def add_line(self, account_phone: str, new_phone_number: str, plan_name: str = "Essentials") -> Dict[str, Any]:
        """
        Add a new line to an account

        Args:
            account_phone: Existing phone number on the account (any format)
            new_phone_number: New phone number to add (any format)
            plan_name: Plan for new line (default: Essentials)

        Returns:
            Success/failure information
        """
        if not account_phone or not new_phone_number:
            return {"error": "Both account phone and new phone number are required"}

        # Normalize phone numbers
        account_phone = normalize_phone_number(account_phone)
        new_phone_number = normalize_phone_number(new_phone_number)

        # Get account from existing phone
        account = self.db.get_account_by_phone(account_phone)
        if not account:
            return {"error": f"No account found for {account_phone}"}

        # Add the line
        success = self.db.add_line(new_phone_number, account["account_id"], plan_name)
        if not success:
            return {"error": f"Failed to add line. Phone number {new_phone_number} may already exist"}

        plan = self.db.get_available_plans()[plan_name]
        return {
            "success": True,
            "new_phone_number": new_phone_number,
            "plan_name": plan_name,
            "monthly_cost": plan["monthly_cost"],
            "account_id": account["account_id"]
        }

    def remove_line(self, phone_number: str) -> Dict[str, Any]:
        """
        Remove a phone line

        Args:
            phone_number: Phone number to remove (any format)

        Returns:
            Success/failure information
        """
        if not phone_number:
            return {"error": "Phone number is required"}

        # Normalize phone number format
        phone_number = normalize_phone_number(phone_number)

        # Get line info before removing
        line = self.db.get_phone_line(phone_number)
        if not line:
            return {"error": f"Phone number {phone_number} not found"}

        # Check if it's the only line on the account
        all_lines = self.db.get_all_lines_for_account(phone_number)
        if len(all_lines) <= 1:
            return {
                "error": "Cannot remove the only line on an account",
                "requires_escalation": True
            }

        success = self.db.remove_line(phone_number)
        if not success:
            return {"error": "Failed to remove line"}

        return {
            "success": True,
            "removed_phone_number": phone_number,
            "previous_plan": line["current_plan"]
        }

    def get_account_info(self, phone_number: str) -> Dict[str, Any]:
        """
        Get account information using a phone number

        Args:
            phone_number: Phone number on the account (any format)

        Returns:
            Account details with all associated lines
        """
        if not phone_number:
            return {"error": "Phone number is required"}

        # Normalize phone number format
        phone_number = normalize_phone_number(phone_number)

        account = self.db.get_account_by_phone(phone_number)
        if not account:
            return {"error": f"No account found for {phone_number}"}

        # Get all lines on the account
        all_lines = self.db.get_all_lines_for_account(phone_number)

        return {
            "account_id": account["account_id"],
            "account_holder": account["account_holder"],
            "email": account["email"],
            "status": account["account_status"],
            "total_lines": len(all_lines),
            "lines": [
                {
                    "phone_number": line["phone_number"],
                    "plan": line["current_plan"],
                    "monthly_cost": line["monthly_cost"],
                    "status": line["line_status"]
                }
                for line in all_lines
            ]
        }
