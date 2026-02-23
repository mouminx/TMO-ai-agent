"""
Mock Database Module
Simulates a T-Mobile backend database with customer accounts, phone lines, and data usage.
"""

import json
import os
from typing import Dict, Optional, Any


class MockDatabase:
    """Mock database for T-Mobile customer data"""

    def __init__(self, data_file: str = "src/database/data.json"):
        """Initialize the mock database from a JSON file"""
        self.data_file = data_file
        self.data = self._load_data()

    def _load_data(self) -> Dict[str, Any]:
        """Load data from JSON file"""
        if not os.path.exists(self.data_file):
            raise FileNotFoundError(f"Database file not found: {self.data_file}")

        with open(self.data_file, 'r') as f:
            return json.load(f)

    def _save_data(self) -> None:
        """Save data back to JSON file (for modifications)"""
        with open(self.data_file, 'w') as f:
            json.dump(self.data, f, indent=2)

    # READ OPERATIONS

    def get_phone_line(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """Get phone line information"""
        return self.data.get("phone_lines", {}).get(phone_number)

    def get_account_by_phone(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """Get account information using phone number"""
        line = self.get_phone_line(phone_number)
        if line:
            account_id = line.get("account_id")
            return self.data.get("accounts", {}).get(account_id)
        return None

    def get_data_usage(self, phone_number: str, period: str = "current_month") -> Optional[Dict[str, Any]]:
        """Get data usage for a phone number"""
        usage = self.data.get("data_usage", {}).get(phone_number, {})
        return usage.get(period)

    def get_current_plan(self, phone_number: str) -> Optional[Dict[str, Any]]:
        """Get current plan for a phone number"""
        line = self.get_phone_line(phone_number)
        if line:
            plan_name = line.get("current_plan")
            return self.data.get("available_plans", {}).get(plan_name)
        return None

    def get_available_plans(self) -> Dict[str, Dict[str, Any]]:
        """Get all available plans"""
        return self.data.get("available_plans", {})

    def get_all_lines_for_account(self, phone_number: str) -> list:
        """Get all phone lines associated with an account"""
        account = self.get_account_by_phone(phone_number)
        if not account:
            return []

        account_id = account["account_id"]
        lines = []
        for number, line_info in self.data.get("phone_lines", {}).items():
            if line_info.get("account_id") == account_id:
                lines.append({**line_info, "phone_number": number})
        return lines

    # WRITE OPERATIONS

    def change_plan(self, phone_number: str, new_plan_name: str) -> bool:
        """Change the plan for a phone number"""
        # Validate plan exists
        if new_plan_name not in self.data.get("available_plans", {}):
            return False

        # Validate phone line exists
        if phone_number not in self.data.get("phone_lines", {}):
            return False

        # Update plan
        new_plan = self.data["available_plans"][new_plan_name]
        self.data["phone_lines"][phone_number]["current_plan"] = new_plan_name
        self.data["phone_lines"][phone_number]["monthly_cost"] = new_plan["monthly_cost"]

        # Update data limit in usage tracking
        if phone_number in self.data.get("data_usage", {}):
            self.data["data_usage"][phone_number]["current_month"]["limit_gb"] = new_plan["data_limit_gb"]

        self._save_data()
        return True

    def add_line(self, phone_number: str, account_id: str, plan_name: str = "Essentials") -> bool:
        """Add a new phone line to an account"""
        # Validate account exists
        if account_id not in self.data.get("accounts", {}):
            return False

        # Validate phone number doesn't already exist
        if phone_number in self.data.get("phone_lines", {}):
            return False

        # Validate plan exists
        if plan_name not in self.data.get("available_plans", {}):
            return False

        plan = self.data["available_plans"][plan_name]

        # Add phone line
        self.data["phone_lines"][phone_number] = {
            "phone_number": phone_number,
            "account_id": account_id,
            "line_status": "active",
            "current_plan": plan_name,
            "monthly_cost": plan["monthly_cost"]
        }

        # Initialize data usage
        self.data["data_usage"][phone_number] = {
            "current_month": {
                "used_gb": 0.0,
                "limit_gb": plan["data_limit_gb"],
                "period": "Feb 2026"
            },
            "last_month": {
                "used_gb": 0.0,
                "limit_gb": plan["data_limit_gb"],
                "period": "Jan 2026"
            }
        }

        self._save_data()
        return True

    def remove_line(self, phone_number: str) -> bool:
        """Remove a phone line"""
        if phone_number not in self.data.get("phone_lines", {}):
            return False

        # Remove from phone_lines
        del self.data["phone_lines"][phone_number]

        # Remove from data_usage if exists
        if phone_number in self.data.get("data_usage", {}):
            del self.data["data_usage"][phone_number]

        self._save_data()
        return True
