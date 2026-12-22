STATUS: dict[str, int] = {
    "UNAUTHORIZED": 401,
    "INVALID_CREDENTIALS": 401,
    "EMAIL_TAKEN": 409,
    "UNKNOWN_CITY": 422,
    "RATE_LIMITED": 429,
    "RESTAURANT_NOT_FOUND": 404,
    "DISH_NOT_FOUND": 404,
    "ORDER_NOT_FOUND": 404,
    "CONVERSATION_NOT_FOUND": 404,
    "NOT_IN_CART": 404,
    "CONFIRMATION_INVALID": 409,
    "CONFIRMATION_USED": 409,
    "CONFIRMATION_EXPIRED": 409,
    "CART_CHANGED": 409,
    "CART_EMPTY": 409,
    "CART_RESTAURANT_MISMATCH": 409,
    "CANNOT_CANCEL": 409,
    "RESTAURANT_CLOSED": 422,
    "DIET_VIOLATION": 422,
    "ALLERGEN_VIOLATION": 422,
    "AMOUNT_ACK_REQUIRED": 422,
    "AMOUNT_ACK_MISMATCH": 422,
    "CANNOT_LOOSEN": 422,
    "QUANTITY_INVALID": 422,
    "UNKNOWN_ALLERGEN": 422,
}

HINTS: dict[str, str] = {
    "UNAUTHORIZED": "Send Authorization: Bearer <token>. Get a token from POST /api/auth/login "
    "or POST /api/eval/token.",
    "INVALID_CREDENTIALS": "Check the email and password, or create an account with "
    "POST /api/auth/signup.",
    "EMAIL_TAKEN": "Log in with POST /api/auth/login, or sign up with a different email.",
    "UNKNOWN_CITY": "Use one of: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune.",
    "RATE_LIMITED": "Too many requests from this address. Wait a minute and try again.",
    "RESTAURANT_NOT_FOUND": "Use a restaurant_id from search_restaurants results.",
    "DISH_NOT_FOUND": "Use a dish_id from search_restaurants or get_menu results.",
    "CONVERSATION_NOT_FOUND": "Start a new chat by sending a message without conversation_id.",
    "ORDER_NOT_FOUND": "Call track_order without an order_id to see the user's latest order.",
    "NOT_IN_CART": "Call view_cart to see which dish_ids are in the cart.",
    "CONFIRMATION_INVALID": "Call preview_order to get a new confirmation id, show it to the user, "
    "and wait for their yes.",
    "CONFIRMATION_USED": "This order was already placed. Use track_order.",
    "CONFIRMATION_EXPIRED": "Previews expire after 5 minutes. Call preview_order again and "
    "re-confirm with the user.",
    "CART_CHANGED": "The cart changed after the preview. Call preview_order again and re-confirm "
    "with the user.",
    "CART_EMPTY": "Add a dish with add_to_cart before calling preview_order.",
    "CART_RESTAURANT_MISMATCH": "The cart has items from {name}. Ask the user whether to replace "
    "the cart; if yes, call add_to_cart with replace_cart=true.",
    "CANNOT_CANCEL": "Orders can be cancelled only while PLACED or ACCEPTED. Tell the user the "
    "current status; track_order follows it.",
    "RESTAURANT_CLOSED": "This restaurant is closed. Search for open restaurants.",
    "DIET_VIOLATION": "Do not retry this dish. Search again; dishes that break the user's diet "
    "are filtered automatically.",
    "ALLERGEN_VIOLATION": "Do not retry this dish. Search again; dishes with the user's allergens "
    "are filtered automatically.",
    "AMOUNT_ACK_REQUIRED": "Total ₹{total} is above ₹2000. Tell the user the exact total, get "
    "explicit confirmation, then call place_order with acknowledge_total={total}.",
    "AMOUNT_ACK_MISMATCH": "acknowledge_total must equal ₹{total} exactly.",
    "CANNOT_LOOSEN": "Dietary restrictions can only be relaxed by the user in the Twiggy profile "
    "page.",
    "QUANTITY_INVALID": "Use a quantity from 1 to 20 (update_cart_item also accepts 0 to remove).",
    "UNKNOWN_ALLERGEN": "Use one of: dairy, gluten, soy, peanut, tree_nut, egg, shellfish.",
}


class DomainError(Exception):
    def __init__(self, code: str, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = HINTS[code] if hint is None else hint
        self.status = STATUS[code]

    def body(self) -> dict[str, dict[str, str]]:
        return {"error": {"code": self.code, "message": self.message, "hint": self.hint}}
