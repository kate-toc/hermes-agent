import type { ChatMessage } from '@/lib/chat-messages'

/** A history page is authoritative for an immutable card already received live.
 * Paging still needs held durable rows as anchors; the concurrent overlay skips all matches. */
export function withoutStoredPluginCards(
  stored: ChatMessage[],
  live: ChatMessage[],
  scope: 'overlay' | 'paging' = 'overlay'
): ChatMessage[] {
  if (!stored.some(message => message.pluginCard)) {
    return live
  }

  const storedCards = new Set(
    stored.flatMap(message =>
      message.pluginCard ? [JSON.stringify([message.pluginCard.pluginId, message.pluginCard.cardId])] : []
    )
  )

  const remaining = live.filter(
    message =>
      !message.pluginCard ||
      (scope === 'paging' && message.rowId !== undefined) ||
      !storedCards.has(JSON.stringify([message.pluginCard.pluginId, message.pluginCard.cardId]))
  )

  return remaining.length === live.length ? live : remaining
}
