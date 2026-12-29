/**
 * SlideDrawer — animated side panel sliding from the right. It is a modal dialog (#1433): the focus goes into it when it opens, does not leave it with Tab, and goes back to what opened it.
 *
 * Usage:
 *   <SlideDrawer open={open} onClose={() => setOpen(false)} title="Jugador">
 *     <PlayerDetail player={player} />
 *   </SlideDrawer>
 */
import { type KeyboardEvent as ReactKeyboardEvent, type ReactNode, useEffect, useRef } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { X } from 'lucide-react'
import { cn } from '@/lib/utils'

interface Props {
  open: boolean
  onClose: () => void
  title?: string
  /** Width of the drawer. Defaults to 'md' (480px) */
  size?: 'sm' | 'md' | 'lg'
  children: ReactNode
}

const SIZES = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-xl',
}

const FOCUSABLE = 'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), summary, [tabindex="0"]'

/** Tab goes round inside the panel. */
function keepInside(event: ReactKeyboardEvent<HTMLDivElement>) {
  if (event.key !== 'Tab') return
  const panel = event.currentTarget
  const stops = [...panel.querySelectorAll<HTMLElement>(FOCUSABLE)]
  const [first, last] = [stops[0], stops[stops.length - 1]]
  const at = document.activeElement
  if (event.shiftKey ? at !== first && at !== panel : at !== last) return
  event.preventDefault()
  ;(event.shiftKey ? last : first)?.focus()
}

export default function SlideDrawer({
  open,
  onClose,
  title,
  size = 'md',
  children,
}: Props) {
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const opener = document.activeElement as HTMLElement | null
    panel.current?.focus({ preventScroll: true })
    return () => opener?.focus()
  }, [open])

  // Close on Escape
  useEffect(() => {
    if (!open) return
    const handler = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [open, onClose])

  return (
    <AnimatePresence>
      {open && (
        <>
          {/* Backdrop */}
          <motion.div
            key="backdrop"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="fixed inset-0 bg-black/50 z-40 backdrop-blur-sm"
            onClick={onClose}
          />

          {/* Panel */}
          <motion.div
            key="panel"
            ref={panel}
            role="dialog"
            aria-modal="true"
            aria-label={title}
            tabIndex={-1}
            onKeyDown={keepInside}
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 30, stiffness: 300 }}
            className={cn(
              'fixed right-0 top-0 bottom-0 w-full bg-surface border-l border-line',
              'flex flex-col z-50 shadow-panel focus-visible:ring-0',
              SIZES[size],
            )}
          >
            {/* Header */}
            <div className="flex items-center justify-between px-5 py-4 border-b border-line shrink-0">
              {title && (
                <h2 className="text-sm font-semibold text-ink">{title}</h2>
              )}
              <button
                onClick={onClose}
                className="ml-auto p-1 rounded hover:bg-surface-raised text-ink-muted hover:text-ink transition-colors"
                aria-label="Cerrar"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Content */}
            <div className="flex-1 overflow-y-auto px-5 py-4">
              {children}
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}
