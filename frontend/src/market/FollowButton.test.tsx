import { beforeEach, describe, expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import FollowButton from './FollowButton'
import { resetCandidatesStore, useCandidates } from './candidatesStore'

function Count() {
  const { list } = useCandidates()
  return <p data-testid="n">{list.length}</p>
}

describe('FollowButton', () => {
  beforeEach(() => { localStorage.clear(); resetCandidatesStore() })

  it('follows and unfollows a person, saying so with aria-pressed and the name', () => {
    render(<><FollowButton personId="feb:1" name="ANA" /><Count /></>)
    const button = screen.getByRole('button', { name: 'Seguir a ANA' })
    expect(button).toHaveAttribute('aria-pressed', 'false')
    fireEvent.click(button)
    expect(screen.getByRole('button', { name: 'Dejar de seguir a ANA' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByTestId('n')).toHaveTextContent('1')
    fireEvent.click(screen.getByRole('button', { name: 'Dejar de seguir a ANA' }))
    expect(screen.getByTestId('n')).toHaveTextContent('0')
  })

  it('says the list is full instead of adding a person past the limit', () => {
    const full = Array.from({ length: 100 }, (_, i) => ({ id: `feb:${i}`, status: 'following', note: '' }))
    localStorage.setItem('talent-candidates', JSON.stringify({ v: 1, list: full }))
    resetCandidatesStore()
    render(<FollowButton personId="feb:999" name="ZOE" />)
    fireEvent.click(screen.getByRole('button', { name: 'Seguir a ZOE' }))
    expect(screen.getByRole('alert')).toHaveTextContent(/lista está llena/i)
    expect(screen.getByRole('button', { name: 'Seguir a ZOE' })).toHaveAttribute('aria-pressed', 'false')
  })
})
