export type SseEvent = { event: string; data: unknown }

export function parseBlock(block: string): SseEvent | null {
  let event = 'message'
  const data: string[] = []
  for (const raw of block.split('\n')) {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw
    if (line === '' || line.startsWith(':')) continue
    const colon = line.indexOf(':')
    const field = colon < 0 ? line : line.slice(0, colon)
    const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
    if (field === 'event') event = value
    else if (field === 'data') data.push(value)
  }
  return data.length ? { event, data: JSON.parse(data.join('\n')) } : null
}

export async function* readEvents(chunks: AsyncIterable<string>): AsyncGenerator<SseEvent> {
  let buffer = ''
  for await (const chunk of chunks) {
    buffer += chunk.replaceAll('\r\n', '\n')
    let end = buffer.indexOf('\n\n')
    while (end >= 0) {
      const parsed = parseBlock(buffer.slice(0, end))
      buffer = buffer.slice(end + 2)
      if (parsed) yield parsed
      end = buffer.indexOf('\n\n')
    }
  }
}

export function textChunks(res: Response): AsyncIterable<string> {
  if (!res.body) throw new Error('The server sent no stream.')
  return res.body.pipeThrough(new TextDecoderStream())
}
