import { useEffect, useState } from 'react'
import { api, type OrderView, rupees, STATUS_LABELS } from '../api'

const when = (iso: string) =>
  new Date(iso).toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })

export default function RecentOrders() {
  const [orders, setOrders] = useState<OrderView[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api<OrderView[]>('/api/orders')
      .then(setOrders)
      .catch((err: Error) => setError(err.message))
  }, [])

  return (
    <section className="form orders" aria-labelledby="orders-title">
      <h2 id="orders-title">Recent orders</h2>
      {error && (
        <p className="warn" role="alert">
          Your orders could not be loaded: {error}
        </p>
      )}
      {orders?.length === 0 && <p className="muted">No orders yet.</p>}
      {orders && orders.length > 0 && (
        <ul>
          {orders.map((order) => (
            <li key={order.order_id}>
              <strong>{order.restaurant_name}</strong>, {rupees(order.total)}
              <span className="muted">
                {STATUS_LABELS[order.status] ?? order.status}, placed {when(order.timeline[0].at)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
