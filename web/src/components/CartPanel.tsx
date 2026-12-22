import { type Cart, rupees } from '../api'

export default function CartPanel({ cart, open }: { cart: Cart | null; open: boolean }) {
  const lines = cart?.lines ?? []
  const count = lines.reduce((sum, line) => sum + line.quantity, 0)
  return (
    <details className="cart" open={open}>
      <summary>
        <span>Your cart</span>{' '}
        <span className="cart-sum">{count ? `${count} item${count > 1 ? 's' : ''}, ${rupees(cart!.total)}` : 'empty'}</span>
      </summary>
      {count === 0 ? (
        <p className="muted">Nothing here yet. Ask Genie for something to eat.</p>
      ) : (
        <>
          <p className="cart-restaurant">{cart!.restaurant_name}</p>
          <ul className="cart-lines">
            {lines.map((line) => (
              <li key={line.dish_id}>
                <span>
                  {line.name} <span className="muted">x {line.quantity}</span>
                </span>
                <span>{rupees(line.line_total)}</span>
              </li>
            ))}
          </ul>
          <p className="cart-total">
            <span>Total</span>
            <span>{rupees(cart!.total)}</span>
          </p>
          {cart!.eta_minutes !== null && <p className="muted">Arrives in about {cart!.eta_minutes} min</p>}
          {cart!.over_budget && <p className="warn">Above your usual budget.</p>}
          {cart!.warnings.map((text) => (
            <p key={text} className="warn">
              {text}
            </p>
          ))}
        </>
      )}
    </details>
  )
}
