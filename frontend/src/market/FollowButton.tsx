/** Follow / stop following a person in the list of candidates (#1319); the state is the shared list, so every button agrees. */
import { useState } from 'react'
import { Star } from 'lucide-react'
import Button from '@/components/ui/Button'
import { MAX_CANDIDATES } from './candidates'
import { useCandidates } from './candidatesStore'

export default function FollowButton({ personId, name, size = 'sm' }: { personId: string; name: string; size?: 'sm' | 'md' }) {
  const { list, add, remove } = useCandidates()
  const [full, setFull] = useState(false)
  const following = list.some(c => c.id === personId)
  const toggle = () => {
    if (following) { remove(personId); setFull(false); return }
    setFull(add(personId))
  }
  return (
    <span className="inline-flex flex-col items-start gap-1">
      <Button variant={following ? 'secondary' : 'ghost'} size={size} icon={Star} aria-pressed={following}
        aria-label={following ? `Dejar de seguir a ${name}` : `Seguir a ${name}`} onClick={toggle}>
        {following ? 'Siguiendo' : 'Seguir'}
      </Button>
      {full && <span role="alert" className="text-xs text-bad">La lista está llena ({MAX_CANDIDATES} personas): quita a alguien para añadir más.</span>}
    </span>
  )
}
