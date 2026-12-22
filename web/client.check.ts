import assert from 'node:assert/strict'
import { readEvents } from './src/sse.ts'
import { plain } from './src/text.ts'
import { previewState } from './src/preview.ts'

async function collect(chunks: string[]) {
  async function* source() {
    yield* chunks
  }
  const events = []
  for await (const event of readEvents(source())) events.push(event)
  return events
}

const split = await collect(['event: tok', 'en\ndata: {"text":', ' "hi"}\n', '\n: ping\n\nevent: done\ndata: {}\n\n'])
assert.deepEqual(split, [
  { event: 'token', data: { text: 'hi' } },
  { event: 'done', data: {} },
])

const crlf = await collect(['event: cart\r\ndata: {"total": 343}\r\n\r\n'])
assert.deepEqual(crlf, [{ event: 'cart', data: { total: 343 } }])

const partial = await collect(['event: done\ndata: {}\n'])
assert.deepEqual(partial, [])

assert.equal(
  plain('Found:\n*   **Kadai Paneer:** ₹184\n- Dal ₹120\nTotal 2 * 3 = 6'),
  'Found:\n• Kadai Paneer: ₹184\n• Dal ₹120\nTotal 2 * 3 = 6',
)

const bill = { kind: 'preview', preview: {} } as const
const added = (ok: boolean) => ({ kind: 'tool', id: 'c1', name: 'add_to_cart', args: {}, result: { ok } }) as const
assert.equal(previewState([bill], 0, false), 'open')
assert.equal(previewState([bill], 0, true), 'busy')
assert.equal(previewState([bill, { kind: 'user', text: 'Place this order.', confirm: true }], 0, true), 'busy')
assert.equal(previewState([bill, { kind: 'user', text: 'add a coke' }], 0, false), 'stale')
assert.equal(previewState([bill, added(true)], 0, false), 'stale')
assert.equal(previewState([bill, added(false)], 0, false), 'open')
assert.equal(previewState([bill, bill], 0, false), 'stale')
assert.equal(previewState([bill, { kind: 'order', orderId: 'o1' }], 0, false), 'placed')

console.log('sse parser, text cleanup and preview state ok')
