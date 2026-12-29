import { useState } from 'react'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import SlideDrawer from './SlideDrawer'

// Issue #1433: opened with the keyboard, the panel was not announced and the focus stayed on the page behind it.
function Page() {
  const [open, setOpen] = useState(false)
  const [count, setCount] = useState(0)
  return (
    <>
      <button onClick={() => setOpen(true)}>Abrir</button>
      <SlideDrawer open={open} onClose={() => setOpen(false)} title="A. UNO"><button onClick={() => setCount(c => c + 1)}>Dentro {count}</button></SlideDrawer>
    </>
  )
}

it('is a dialog with its title: the focus goes into it, stays in it and, when it closes, back to what opened it', async () => {
  const user = userEvent.setup()
  render(<Page />)
  const opener = screen.getByRole('button', { name: 'Abrir' })
  await user.click(opener)
  const dialog = screen.getByRole('dialog', { name: 'A. UNO' })
  expect(dialog).toHaveFocus()
  await user.tab()
  expect(screen.getByRole('button', { name: 'Cerrar' })).toHaveFocus()
  await user.tab({ shift: true })
  expect(screen.getByRole('button', { name: 'Dentro 0' })).toHaveFocus()
  await user.keyboard('{Enter}')
  expect(screen.getByRole('button', { name: 'Dentro 1' })).toHaveFocus()                 // drawing the page again does not move it
  await user.tab()
  expect(screen.getByRole('button', { name: 'Cerrar' })).toHaveFocus()
  await user.keyboard('{Escape}')
  expect(opener).toHaveFocus()
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})
