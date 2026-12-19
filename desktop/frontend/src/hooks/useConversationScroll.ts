import { useLayoutEffect, useRef, useState } from 'react'

// Small enough to allow deliberate reading one line above the latest reply.
const BOTTOM_TOLERANCE = 12

export function followConversation(view: HTMLElement, feed: HTMLElement, onPaused: (paused: boolean) => void) {
  let paused = false
  const updatePosition = () => {
    const away = view.scrollHeight - view.clientHeight - view.scrollTop > BOTTOM_TOLERANCE
    if (away === paused) return
    paused = away
    onPaused(paused)
  }
  const latest = () => {
    view.scrollTop = view.scrollHeight
    if (paused) onPaused(false)
    paused = false
  }
  // Observe layout changes, including late images and a growing composer. Typing or
  // receiving another token on the same line does not require a new scroll.
  const observer = new ResizeObserver(() => {
    if (paused) updatePosition()
    else latest()
  })
  observer.observe(view)
  observer.observe(feed)
  view.addEventListener('scroll', updatePosition, { passive: true })
  latest()
  return {
    latest,
    dispose() {
      observer.disconnect()
      view.removeEventListener('scroll', updatePosition)
    },
  }
}

export function useConversationScroll(conversationId: number | null, empty: boolean) {
  const viewport = useRef<HTMLDivElement>(null)
  const feed = useRef<HTMLDivElement>(null)
  const controller = useRef<ReturnType<typeof followConversation> | null>(null)
  const [paused, setPaused] = useState(false)

  useLayoutEffect(() => {
    setPaused(false)
    if (empty || !viewport.current || !feed.current) return
    const active = followConversation(viewport.current, feed.current, setPaused)
    controller.current = active
    return () => {
      active.dispose()
      controller.current = null
    }
  }, [conversationId, empty])

  const jump = () => {
    controller.current?.latest()
    viewport.current?.focus({ preventScroll: true })
  }
  return { viewport, feed, paused, jump }
}
