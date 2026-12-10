// How far a datum of the bio can be trusted, in the words of the pages (#1316): the profile and the list of candidates say it the same way. The levels are `BioTrust` (`data.ts`); `staff` has its own label.
export const TRUST_LABEL: Record<string, { text: string; title: string }> = {
  verified: { text: 'Verificado en varias fuentes', title: 'Dos o más fuentes distintas dicen lo mismo' },
  single: { text: 'Una sola fuente', title: 'Solo una fuente lo dice: conviene contrastarlo' },
  staff: { text: 'Corregido por el staff', title: 'Dato decidido por el staff de BasketLab, por encima de cualquier fuente' },
  declared: { text: 'Declarada por el club', title: 'FEB deja la posición a criterio del club y es poco fiable' },
}
