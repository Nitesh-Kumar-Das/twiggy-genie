import re
from typing import Any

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


class Speech:
    def __init__(self) -> None:
        self.rest = ""
        self.held: list[str] = []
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

    def finish(self, drop_questions: bool) -> str:
        left = [*self.held, self.rest]
        if drop_questions:
            left = [sentence for sentence in left if "?" not in sentence]
        return self._show("".join(left))
