/** The pages a competition offers (issue #780): the ones that need a section of `web-data` only appear once the publication has it for that competition.
 *  A page is deployed with the web, its data a while later (the publication takes up to an hour): until then it is hidden, not «coming soon». */
import { useQuery } from '@tanstack/react-query'
import { publishedSectionsOf } from '@/webdata/client'
import { NAV_GROUPS, type NavGroup, type PageRequirement } from './nav'

/** The sections `collection` has published, or `null` while they are not known: the publication is being read or could not be (which the shell says, #1432). */
export function usePublishedSections(collection: string | undefined, needed: boolean): Set<string> | null {
  const { data } = useQuery({ queryKey: ['published-sections', collection], queryFn: () => publishedSectionsOf(collection!), enabled: needed && Boolean(collection) })
  return data ?? null
}

/** Whether a page with this requirement is offered: only when the sections are known and include it. */
export function isOffered(requires: PageRequirement | undefined, sections: Set<string> | null): boolean {
  if (!requires) return true
  return sections !== null && sections.has(requires.section)
}

const NEEDS_PUBLICATION = NAV_GROUPS.some(g => g.items.some(i => i.requires))

export function useVisibleNavGroups(collection: string | undefined): NavGroup[] {
  const sections = usePublishedSections(collection, NEEDS_PUBLICATION)
  return NAV_GROUPS.map(group => ({ ...group, items: group.items.filter(item => isOffered(item.requires, sections)) })).filter(group => group.items.length > 0)      // a group whose pages are all hidden has no heading alone (#850)
}
