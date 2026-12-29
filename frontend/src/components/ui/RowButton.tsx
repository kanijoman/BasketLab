/**
 * What a row of a list opens or chooses, as a button on its name (#1433): the row itself answers the mouse only, and with this the keyboard and the screen reader get there too. The row keeps its `onClick` (the whole of
 * it can be pressed); the button does not let the press go on to it, or it would count twice. Guide: docs/UI.md.
 */
import type { ReactNode } from 'react'

interface Props {
  onPress: () => void
  /** For a row that stays chosen: whether it is */
  pressed?: boolean
  /** Its name, when its content does not say it */
  label?: string
  children: ReactNode
}

export default function RowButton({ onPress, pressed, label, children }: Props) {
  return (
    <button type="button" aria-pressed={pressed} aria-label={label} onClick={event => { event.stopPropagation(); onPress() }}
      className="block w-full rounded text-left focus-visible:ring-inset focus-visible:ring-offset-0">
      {children}
    </button>
  )
}
