import re
from typing import Any

from app.agent.gate import CART_MUTATIONS, Message, tool_results
from app.core.ranking import has_all_words
from app.core.synonyms import NUMBER_WORDS

ASK = "Place this order for ₹{total}? (yes / haan)"
ASK_ABOVE_LIMIT = (
    'Place this order for ₹{total}? It is above ₹2,000, so reply "confirm {total}" '
    "or tap Place order."
)
AMOUNT_REMINDER = (
    "This order is above ₹2,000. To place it, reply 'confirm {total}' or tap Place order."
)
OVER_BUDGET = "This is over your usual budget."
NAMED_DISH_FOUND = (
    "The user named this dish and it is available. If they want to order it, call add_to_cart now "
    "with the single best match and the quantity they asked for, then preview_order. Don't list "
    "options and don't ask which one: they can change the pick at the bill."
)
FILLER_WORDS = NUMBER_WORDS | frozenset(
    "a an the and or with of for in from some any me my please aur ya ka ke ki".split()
)
QUESTION = re.compile(r"[?؟]")
NOT_AN_ORDER = re.compile(
    r"[?؟]|\b(show|list|options?|compare|which|what|menu|dikha\w*|batao|bata do|bataiye|"
    r"kaun ?s[aei]|kons[aei]|don['’]?t|do not|nahin?)\b",
    re.IGNORECASE,
)
SENTENCE_END = re.compile(r"(?<!\bRs)(?<!\brs)[.!?؟।]+[\"')\]]*\s+|\n+")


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


def _has_meaningful_words(wanted: str, texts: list[str]) -> bool:
    present = re.findall(r"\w+", " ".join(texts).lower())
    words = [w for w in re.findall(r"\w+", wanted.lower()) if w not in FILLER_WORDS]
    return all(any(p.startswith(w.removesuffix("s")) for p in present) for w in words)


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
            if not body["results"]:
                missing[wanted.lower()] = wanted
    names = [line["name"] for line in preview["lines"]]
    typed = [m["content"] for m in [*history, *turn] if m["role"] == "user"]
    unmatched = [
        f'"{wanted}"'
        for wanted in missing.values()
        if _has_meaningful_words(wanted, typed) and not _has_meaningful_words(wanted, names)
    ]
    return f"No exact match for {', '.join(unmatched)}." if unmatched else ""


def named_dish_found(user_message: str, messages: list[Message]) -> bool:
    called = {c["function"]["name"] for m in messages for c in m.get("tool_calls") or []}
    if NOT_AN_ORDER.search(user_message) or called & {
        *CART_MUTATIONS,
        "preview_order",
        "place_order",
    }:
        return False
    found = False
    for name, args, body in tool_results(messages):
        query = args.get("query")
        if name != "search_restaurants" or not query:
            continue
        if not body["results"]:
            return False
        found = found or (
            has_all_words(query, user_message)
            and any(
                place["is_open"] and has_all_words(query, dish["name"])
                for place in body["results"]
                for dish in place["top_dishes"]
            )
        )
    return found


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
            if self.held or QUESTION.search(sentence):
                self.held.append(sentence)
            else:
                ready += sentence
        return self._show(ready)

    def finish(self, drop_questions: bool, question_last: bool = False) -> str:
        left = [*self.held, self.rest]
        questions = [sentence for sentence in left if QUESTION.search(sentence)]
        others = [sentence for sentence in left if not QUESTION.search(sentence)]
        dropped: list[str] = []
        if drop_questions:
            left, dropped = others, questions
        elif question_last and questions:
            text, dropped = "".join(others).strip(), questions[1:]
            gap = "\n\n" if "\n" in text else " "
            left = [f"{text}{gap}" if text else "", questions[0].strip()]
        self.dropped = [sentence.strip() for sentence in dropped]
        return self._show("".join(left))
