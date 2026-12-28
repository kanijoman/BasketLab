// The links of a profile for the administrator of the project (#1413): which player of the other sources this person is and which other ids of FEB they had, with why each one was linked and a button to say it is somebody
// else. A wrong automatic link does not wait in the review queue, so here is where it is seen. The decision is one of the queue (`DecideControl`): the pipeline applies it with the next publication, which takes the link
// out of the profile, and from then on it is undone on the queue. Nobody else has the card or downloads its file.
import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import Button from '@/components/ui/Button'
import Card from '@/components/ui/Card'
import { loadPersonLinks } from './data'
import { Facts, idLine } from './ReviewCase'
import { appliedOf } from './reviewDecisions'
import { DecideControl, ListProblem } from './ReviewQueueStaff'
import { SOURCE_NAME, whyLinked, type PersonLink } from './reviewQueue'
import { canModerate, useTalentSession } from './talentSession'
import { useProposals } from './useProposals'

/** The links of a person, for whoever decides on them, and whether there is something for the card to say (`any`): that they could not be read is not having none. What was read stays in the memory of the page when the
 *  session ends, but it is not shown any more. It is the page who asks for them: a card that asked too would do it again each time the page put it back after a failure. */
export function usePersonLinks(personId: string) {
  const allowed = canModerate(useTalentSession())
  const file = useQuery({ queryKey: ['talent-links'], queryFn: loadPersonLinks, enabled: allowed, retry: false })
  const links = (allowed && file.data?.persons[personId]) || []
  const failed = allowed && file.data === undefined && file.errorUpdateCount > 0         // also while it is asked again: the card stays where it was
  return { file, links, failed, any: failed || links.length > 0 }
}

const titleOf = (link: PersonLink) => `${link.source === 'feb' ? 'Otro id de FEB' : SOURCE_NAME[link.source]}: ${link.name ?? link.external}`

export default function PersonLinks({ personId, file, links, failed }: { personId: string } & ReturnType<typeof usePersonLinks>) {
  const proposals = useProposals()
  const applied = useMemo(() => (proposals.data ? appliedOf(proposals.data) : null), [proposals.data])
  const ids = links.filter(l => l.source === 'feb').map(l => l.external)
  if (failed) {
    const retry = <Button size="sm" variant="ghost" loading={file.isFetching} onClick={() => void file.refetch()}>Reintentar</Button>
    return <Card id="enlaces" title="Enlaces de esta ficha"><p role="alert" className="text-sm text-bad">No se han podido cargar los enlaces de esta ficha. {retry}</p></Card>
  }
  return (
    <Card id="enlaces" title="Enlaces de esta ficha">
      <p className="mb-3 text-xs text-ink-muted">
        Quién es en las otras fuentes y con qué otros ids ha estado en FEB. Si algo no es de esta persona, dilo: se guarda al momento y sale de la ficha con la siguiente publicación diaria. Desde entonces se deshace en{' '}
        <Link to="/revision" className="font-medium text-accent-text hover:underline">Revisión de enlaces</Link>, entre los ya decididos.
      </p>
      <ListProblem proposals={proposals} moderating />
      <ul className="divide-y divide-line/60">
        {links.map(link => (
          <li key={link.external} className="space-y-1 py-3 first:pt-0 last:pb-0">
            <h3 className="break-words text-sm font-medium text-ink">{titleOf(link)}</h3>
            <Facts birth={link.birth} trail={link.trail} noGames={null} more={[!link.trail?.length && link.clubs.join(' · '), idLine(link.source, link.external), `Por qué se enlazó: ${whyLinked(link)}.`]} />
            {applied && (
              <DecideControl source={link.source} item={{ ...link, candidates: [] }} candidate={{ feb: personId, name: null, birth: null, aliases: ids.filter(id => id !== link.external) }}
                applied={applied} linked={link.method !== 'staff'} />
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}
