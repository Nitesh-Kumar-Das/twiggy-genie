import type { Preview } from '../api'
import { plain } from '../text'
import OrderTracker from './OrderTracker'
import PreviewCard from './PreviewCard'
import TraceCard, { type ToolResult } from './TraceCard'

export type ChatItem =
  | { kind: 'user'; text: string; confirm?: boolean }
  | { kind: 'assistant' | 'error'; text: string }
  | { kind: 'tool'; id: string; name: string; args: unknown; result?: ToolResult }
  | { kind: 'preview'; preview: Preview }
  | { kind: 'order'; orderId: string }

export type PreviewState = 'open' | 'busy' | 'placed' | 'stale'

type Props = { items: ChatItem[]; previewState: (index: number) => PreviewState; onPlace: () => void }


export default function MessageList({ items, previewState, onPlace }: Props) {
  return (
    <div className="messages" role="log" aria-label="Conversation with Genie">
      {items.map((item, index) => {
        switch (item.kind) {
          case 'tool':
            return <TraceCard key={index} name={item.name} args={item.args} result={item.result} />
          case 'preview':
            return <PreviewCard key={index} preview={item.preview} state={previewState(index)} onPlace={onPlace} />
          case 'order':
            return <OrderTracker key={index} orderId={item.orderId} />
          default:
            return (
              <p key={index} className={`bubble bubble-${item.kind}`}>
                {item.kind === 'assistant' ? plain(item.text) : item.text}
              </p>
            )
        }
      })}
    </div>
  )
}
