import { type Preview, rupees } from '../api'
import type { PreviewState } from './MessageList'

type Props = { preview: Preview; state: PreviewState; onPlace: () => void }

export default function PreviewCard({ preview, state, onPlace }: Props) {
  const until = new Date(preview.expires_at).toLocaleTimeString('en-IN', {
    hour: '2-digit',
    minute: '2-digit',
  })
  return (
    <section className="bill" aria-label="Order preview">
      <h2>{preview.restaurant_name}</h2>
      <table>
        <tbody>
          {preview.lines.map((line) => (
            <tr key={line.dish_id}>
              <td>
                {line.name} x {line.quantity}
              </td>
              <td>{rupees(line.line_total)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td>Total</td>
            <td>{rupees(preview.total)}</td>
          </tr>
        </tfoot>
      </table>
      <p>Deliver to {preview.delivery_address.text}</p>
      <p>Arrives in about {preview.eta_minutes} min</p>
      {preview.requires_amount_ack && <p className="warn">This total is above ₹2,000. Check it before you place the order.</p>}
      {preview.warnings.map((text) => (
        <p key={text} className="warn">
          {text}
        </p>
      ))}
      {state === 'open' || state === 'busy' ? (
        <>
          <button className="place" disabled={state === 'busy'} onClick={onPlace}>
            Place order for {rupees(preview.total)}
          </button>
          <p className="bill-note">This preview holds until {until}. Nothing is ordered until you place it.</p>
        </>
      ) : (
        <p className="bill-note">
          {state === 'placed' ? 'You placed this order.' : 'This preview is out of date. Ask Genie for a new one.'}
        </p>
      )}
    </section>
  )
}
