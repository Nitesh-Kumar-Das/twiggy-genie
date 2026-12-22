import type { ChatItem, PreviewState } from './components/MessageList'

export const CART_CHANGES = new Set(['add_to_cart', 'update_cart_item', 'clear_cart'])

export function previewState(items: ChatItem[], index: number, busy: boolean): PreviewState {
  const after = items.slice(index + 1)
  if (after.some((item) => item.kind === 'order')) return 'placed'
  const stale = after.some(
    (item) =>
      (item.kind === 'user' && !item.confirm) ||
      item.kind === 'preview' ||
      (item.kind === 'tool' && CART_CHANGES.has(item.name) && item.result?.ok),
  )
  if (stale) return 'stale'
  return busy ? 'busy' : 'open'
}
