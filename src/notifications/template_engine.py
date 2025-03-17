import re
from typing import Any


VARIABLE_PATTERN = re.compile(r"\{\{\s*(\w+(?:\.\w+)*)\s*\}\}")


def get_nested_value(data: dict, path: str) -> Any:
    parts = path.split(".")
    current = data
    for part in parts:
        if isinstance(current, dict):
            current = current.get(part, "")
        else:
            return ""
    return current if current is not None else ""


def render_template(template: str, context: dict) -> str:
    def replace_match(match):
        path = match.group(1)
        value = get_nested_value(context, path)
        return str(value)

    return VARIABLE_PATTERN.sub(replace_match, template)


TEMPLATES = {
    "budget_exceeded": "Budget {{budget_name}} ({{account_code}}) has exceeded its threshold. Utilized: {{utilization_pct}}%",
    "transaction_voided": "Transaction {{transaction_id}} has been voided. Reason: {{reason}}",
    "account_closed": "Account {{account_code}} ({{account_name}}) has been closed.",
    "period_closed": "Period {{period_label}} has been closed for {{tenant_name}}.",
    "report_ready": "Report {{report_type}} for period {{start_date}} to {{end_date}} is ready.",
    "approval_required": "Transaction {{transaction_id}} requires your approval.",
    "approval_resolved": "Approval request {{request_id}} has been {{decision}} by {{approver}}.",
}


def render_notification(template_key: str, context: dict) -> str:
    template = TEMPLATES.get(template_key)
    if template is None:
        raise ValueError(f"Unknown template: {template_key}")
    return render_template(template, context)
