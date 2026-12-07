import { useRef, useLayoutEffect, useCallback } from 'react'

export default function AutoResizeTextarea({ value, minHeight = 72, style, ...props }) {
  const ref = useRef(null)

  const syncHeight = useCallback(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    const borderOffset = el.offsetHeight - el.clientHeight
    el.style.height = `${Math.max(minHeight, el.scrollHeight + borderOffset)}px`
  }, [minHeight])

  useLayoutEffect(() => {
    syncHeight()
  }, [value, syncHeight])

  useLayoutEffect(() => {
    const el = ref.current
    if (!el || typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', syncHeight)
      return () => window.removeEventListener('resize', syncHeight)
    }
    const ro = new ResizeObserver(() => syncHeight())
    ro.observe(el)
    return () => ro.disconnect()
  }, [syncHeight])

  return (
    <textarea
      ref={ref}
      value={value}
      rows={1}
      {...props}
      style={{
        width: '100%',
        boxSizing: 'border-box',
        resize: 'none',
        overflowY: 'hidden',
        minHeight,
        ...style,
      }}
    />
  )
}
