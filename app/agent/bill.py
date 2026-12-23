import re
from typing import Any

from app.agent.gate import Message, tool_results
from app.core.ranking import has_all_words

ASK = "Place this order for ₹{total}? (yes / haan)"
ASK_ABOVE_LIMIT = (
    'Place this order for ₹{total}? It is above ₹2,000, so reply "confirm {total}" '
    "or tap Place order."
)
AMOUNT_REMINDER = (
    "This order is above ₹2,000. To place it, reply 'confirm {total}' or tap Place order."
)
OVER_BUDGET = "This is over your usual budget."
SENTENCE_END = re.compile(r"(?<!\bRs)(?<!\brs)[.!?]+[\"')\]]*\s+|\n+")


def bill_text(preview: dict[str, Any]) -> str:
    lines = [f"{x['quantity']} x {x['name']}: ₹{x['line_total']}" for x in preview["lines"]]
    lines.append(
        f"Total ₹{preview['total']} from {preview['restaurant_name']}, about "
        f"{preview['eta_minutes']} minutes to {preview['delivery_address']['text']}."
    )
    lines += [warning.split(": ", 1)[-1] for warning in preview["warnings"]]
    if preview["over_budget"]:
        lines.append(OVER_BUDGET)
    ask = ASK_ABOVE_LIMIT if preview["requires_amount_ack"] else ASK
    return "\n".join(lines) + "\n\n" + ask.format(total=preview["total"])


def missing_note(history: list[Message], turn: list[Message], preview: dict[str, Any]) -> str:
    missing: dict[str, str] = {}
    for messages in (history, turn):
        for name, args, body in tool_results(messages):
            if name == "preview_order" and messages is history:
                missing.clear()
            wanted = args.get("query") or args.get("cuisine")
            if name != "search_restaurants" or not wanted:
                continue
            missing.pop(wanted.lower(), None)
            if body["results"]:
                continue
            reasons = ", ".join(hidden["reason"] for hidden in body["hidden_matches"])
            missing[wanted.lower()] = (
                f'"{wanted}" doesn\'t fit your profile ({reasons})'
                if reasons
                else f'I couldn\'t find "{wanted}"'
            )
    names = [line["name"] for line in preview["lines"]]
    said = [
        text
        for wanted, text in missing.items()
        if not any(has_all_words(wanted, name) for name in names)
    ]
    return f"{'; '.join(said)}, so this bill has {', '.join(names)}." if said else ""


class Speech:
    def __init__(self) -> None:
        self.rest = ""
        self.held: list[str] = []
        self.dropped: list[str] = []
        self.shown = ""

    def _show(self, text: str) -> str:
        self.shown += text
        return text

    def feed(self, text: str) -> str:
        self.rest += text
        ready = ""
        while end := SENTENCE_END.search(self.rest):
            sentence, self.rest = self.rest[: end.end()], self.rest[end.end() :]
            if self.held or "?" in sentence:
                self.held.append(sentence)
            else:
                ready += sentence
        return self._show(ready)

    def finish(self, drop_questions: bool, first_question_only: bool = False) -> str:
        left = [*self.held, self.rest]
        dropped: list[str] = []
        if drop_questions:
            dropped = [sentence for sentence in left if "?" in sentence]
            left = [sentence for sentence in left if "?" not in sentence]
        elif first_question_only and "?" in left[0]:
            left, dropped = [left[0].rstrip()], left[1:]
        self.dropped = [sentence.strip() for sentence in dropped if sentence.strip()]
        return self._show("".join(left))
