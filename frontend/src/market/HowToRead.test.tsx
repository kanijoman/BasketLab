import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import HowToRead from './HowToRead'

describe('HowToRead (#1321)', () => {
  it('is folded by default and carries its text for who opens it', () => {
    render(<HowToRead>Un percentil 80 es mejor que 8 de cada 10.</HowToRead>)
    const details = screen.getByText('Cómo leerlo').closest('details')!
    expect(details).not.toHaveAttribute('open')
    expect(details).toHaveTextContent('Un percentil 80 es mejor que 8 de cada 10.')
  })
})
