import { type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from 'react'
import {
  ApiError,
  type Cart,
  type ChatMessage,
  CONVERSATION_KEY,
  DIET_LABELS,
  type Preview,
  type Profile,
  type UsualOrder,
  api,
  send,
} from '../api'
import CartPanel from '../components/CartPanel'
import MessageList, { type ChatItem } from '../components/MessageList'
import type { ToolResult } from '../components/TraceCard'
import VoiceButton from '../components/VoiceButton'
import { previewState } from '../preview'
import { speak } from '../speech'
import { readEvents, type SseEvent, textChunks } from '../sse'

const DROPPED =
  'The connection dropped before Genie finished. Check your cart, and Recent orders on your Profile page, before you retry.'
const EXAMPLES = ['A paneer dish under ₹250', 'A dosa that arrives in 40 minutes', 'Spicy noodles for two under ₹600']

type EventData = {
  conversation_id: string
  text: string
  id: string
  name: string
  args: unknown
  message: string
  order_id: string
}

export default function Chat({ me, onProfile }: { me: Profile; onProfile: () => void }) {
  const [items, setItems] = useState<ChatItem[]>([])
  const [cart, setCart] = useState<Cart | null>(null)
  const [usual, setUsual] = useState<UsualOrder | null>(null)
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [spoken, setSpoken] = useState(false)
  const [wide] = useState(() => window.matchMedia('(min-width: 860px)').matches)
  const end = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)

  const add = (item: ChatItem) => setItems((prev) => [...prev, item])

  function refreshCart() {
    api<Cart>('/api/cart')
      .then(setCart)
      .catch((err: Error) => add({ kind: 'error', text: `Your cart could not be loaded: ${err.message}` }))
  }

  useEffect(() => {
    refreshCart()
    api<UsualOrder | null>('/api/me/usual')
      .then(setUsual)
      .catch(() => setUsual(null))
    const id = localStorage.getItem(CONVERSATION_KEY)
    if (!id) return
    api<ChatMessage[]>(`/api/chat/${id}`)
      .then((messages) => setItems(messages.map((m) => ({ kind: m.role, text: m.content }))))
      .catch((err: ApiError) => {
        if (err.status === 404) localStorage.removeItem(CONVERSATION_KEY)
        else add({ kind: 'error', text: `Your last chat could not be loaded: ${err.message}` })
      })
  }, [])

  useEffect(() => {
    end.current?.scrollIntoView({ block: 'end' })
  }, [items])

  function appendText(text: string) {
    setItems((prev) => {
      const last = prev.at(-1)
      return last?.kind === 'assistant'
        ? [...prev.slice(0, -1), { ...last, text: last.text + text }]
        : [...prev, { kind: 'assistant', text: text.trimStart() }]
    })
  }

  function handle({ event, data }: SseEvent) {
    const d = data as EventData
    if (event === 'conversation') localStorage.setItem(CONVERSATION_KEY, d.conversation_id)
    else if (event === 'token') appendText(d.text)
    else if (event === 'tool_call') add({ kind: 'tool', id: d.id, name: d.name, args: d.args })
    else if (event === 'tool_result')
      setItems((prev) =>
        prev.map((item) => (item.kind === 'tool' && item.id === d.id ? { ...item, result: data as ToolResult } : item)),
      )
    else if (event === 'cart') setCart(data as Cart)
    else if (event === 'preview') add({ kind: 'preview', preview: data as Preview })
    else if (event === 'order') add({ kind: 'order', orderId: d.order_id })
    else if (event === 'error') add({ kind: 'error', text: d.message })
  }

  async function talk(message: string, confirm = false): Promise<string> {
    setBusy(true)
    add({ kind: 'user', text: confirm ? 'Place this order.' : message, confirm })
    let started = false
    let finished = false
    let reply = ''
    try {
      const conversation_id = localStorage.getItem(CONVERSATION_KEY) ?? undefined
      const res = await send('/api/chat', 'POST', { conversation_id, message: confirm ? '' : message, confirm })
      started = true
      for await (const event of readEvents(textChunks(res))) {
        handle(event)
        if (event.event === 'token') reply += (event.data as EventData).text
        if (event.event === 'done' || event.event === 'error') finished = true
      }
      if (!finished) add({ kind: 'error', text: DROPPED })
    } catch (err) {
      add({ kind: 'error', text: started ? DROPPED : (err as Error).message })
    } finally {
      setBusy(false)
      refreshCart()
    }
    return reply
  }

  function heard(text: string) {
    setDraft(text)
    setSpoken(true)
    box.current?.focus()
  }

  function voiceFailed(error: string) {
    const text =
      error === 'not-allowed'
        ? 'The microphone is blocked. Allow it for this site, or type instead.'
        : `Voice input stopped (${error}). Try again, or type instead.`
    add({ kind: 'error', text })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const message = draft.trim()
    if (!message || busy) return
    setDraft('')
    setSpoken(false)
    talk(message).then((reply) => spoken && speak(reply))
  }

  function onKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  function newChat() {
    localStorage.removeItem(CONVERSATION_KEY)
    setItems([])
  }

  const limits = [DIET_LABELS[me.diet], ...me.allergens.map((a) => `no ${a.replace('_', ' ')}`), me.city]

  return (
    <div className="chat">
      <main className="chat-main">
        <div className="scroll">
          {items.length === 0 ? (
            <div className="empty">
              <h2>What would you like to eat?</h2>
              <p>
                Tell Genie what you feel like, with a budget or a time limit if you have one. You see the bill before
                anything is ordered.
              </p>
              <div className="examples">
                {usual && (
                  <button
                    className="quiet"
                    disabled={busy}
                    onClick={() => talk(`My usual, please: ${usual.dish_name} from ${usual.restaurant_name}`)}
                  >
                    Your usual: {usual.dish_name} from {usual.restaurant_name}
                  </button>
                )}
                {EXAMPLES.map((text) => (
                  <button key={text} className="quiet" disabled={busy} onClick={() => talk(text)}>
                    {text}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <MessageList
              items={items}
              previewState={(index) => previewState(items, index, busy)}
              onPlace={() => talk('', true)}
            />
          )}
          {busy && <p className="working">Genie is working…</p>}
          <div ref={end} />
        </div>
        <form className="composer" onSubmit={submit}>
          <label className="sr-only" htmlFor="message">
            Message Genie
          </label>
          <textarea
            id="message"
            ref={box}
            rows={1}
            maxLength={2000}
            placeholder="Ask for a dish"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKey}
          />
          <VoiceButton disabled={busy} onHeard={heard} onError={voiceFailed} />
          <button disabled={busy || !draft.trim()}>Send</button>
        </form>
      </main>
      <aside className="chat-side">
        <section className="who">
          <p>
            Ordering for <strong>{me.name}</strong>
          </p>
          <p className="muted">{limits.join(', ')}</p>
          <p>
            <button className="link" onClick={onProfile}>
              Change diet or allergies
            </button>
          </p>
        </section>
        <CartPanel cart={cart} open={wide} />
        {items.length > 0 && (
          <button className="quiet" disabled={busy} onClick={newChat}>
            Start a new chat
          </button>
        )}
      </aside>
    </div>
  )
}
