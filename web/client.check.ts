import assert from 'node:assert/strict'
import { readEvents } from './src/sse.ts'
import { plain } from './src/text.ts'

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

console.log('sse parser and text cleanup ok')
