import { useEffect, useState } from 'react'
import { type OrderView, rupees, STATUS_LABELS, send } from '../api'
import { readEvents, textChunks } from '../sse'

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']
const FINAL = new Set(['DELIVERED', 'CANCELLED'])

export default function OrderTracker({ orderId }: { orderId: string }) {
  const [view, setView] = useState<OrderView | null>(null)
  const [problem, setProblem] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const stop = new AbortController()
    async function follow() {
      setProblem('')
      let status = ''
      try {
        const res = await send(`/api/orders/${orderId}/events`, 'GET', undefined, stop.signal)
        for await (const event of readEvents(textChunks(res))) {
          if (event.event === 'status') {
            setView(event.data as OrderView)
            status = (event.data as OrderView).status
          }
          if (event.event === 'error') {
            setProblem(`Tracking stopped: the order could not be read (${(event.data as { code: string }).code}).`)
            return
          }
        }
        if (!FINAL.has(status) && !stop.signal.aborted) setProblem('Tracking paused: the connection closed.')
      } catch (err) {
        if (!stop.signal.aborted) setProblem(`Tracking paused: ${(err as Error).message}`)
      }
    }
    follow()
    return () => stop.abort()
  }, [orderId, attempt])

  const reached = STAGES.findIndex((status) => status === view?.status)
  const delivered = view?.status === 'DELIVERED'
  return (
    <section className="tracker" aria-label="Order tracking">
      <h2>{view ? `${view.restaurant_name}, ${rupees(view.total)}` : 'Order placed'}</h2>
      {view?.status === 'CANCELLED' ? (
        <p className="warn">This order was cancelled.</p>
      ) : (
        <ol className="stages">
          {STAGES.map((status, index) => (
            <li
              key={status}
              className={index < reached || delivered ? 'stage-done' : index === reached ? 'stage-now' : ''}
              aria-current={index === reached ? 'step' : undefined}
            >
              {STATUS_LABELS[status]}
            </li>
          ))}
        </ol>
      )}
      {view && view.status !== 'DELIVERED' && view.status !== 'CANCELLED' && (
        <p className="muted">About {view.minutes_remaining} min to go</p>
      )}
      {problem && (
        <p className="warn">
          {problem} <button className="link" onClick={() => setAttempt(attempt + 1)}>Resume tracking</button>
        </p>
      )}
    </section>
  )
}
