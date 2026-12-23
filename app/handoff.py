"""Build a staff brief from the recorded exchange at the last handoff."""
from .languages import NAMES


# Summarize the request, recent checks and cited sources for a support agent.
def handoff_brief(ticket, rows):
    request = None
    previous_question = None
    checks = []
    brief = None
    for row in rows:
        if row.role == "user" and row.details.get("channel") != "human_support":
            request = {"id": row.id, "text": row.body}
            continue
        if row.role != "assistant":
            continue
        details = row.details
        # Build the brief at the point where the chat requested a handoff.
        if details.get("ticket_id") == ticket.id:
            language = details.get("language", ticket.language)
            brief = {
                "id": row.id,
                "language": NAMES.get(language, language),
                "reason": details.get("escalation_reason") or ticket.reason,
                "request": request,
                "previous_question": previous_question,
                "specialists": list(dict.fromkeys(
                    step["agent"] for step in details.get("trace", [])
                    if step.get("agent") and step["agent"] != "Operations supervisor"
                )),
                "checks": checks[-3:][::-1],
            }
        elif details.get("citations"):
            # Retain the exact cited snapshots, including their synthetic flags.
            # A later document revision or order update may differ.
            checks.append({"id": row.id, "question": request, "sources": details["citations"]})
        previous_question = request
        request = None
    return brief
