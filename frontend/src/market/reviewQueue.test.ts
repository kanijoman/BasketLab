import { describe, expect, it } from 'vitest'
import { LINK_SOURCES } from '../server/store/linkProposals'
import { REVIEW_SOURCES, whyLinked, type PersonLink } from './reviewQueue'

/** The words of the identity links: what the rules of `src/market/identity_link*.py` write (a method and what the two have in common) as the staff reads it. */
describe('the sources of the links', () => {
  it('the page has a name for every source whose decisions the server takes: one it did not know would be decided nowhere', () => {
    expect(REVIEW_SOURCES.map(([source]) => source).sort()).toEqual([...LINK_SOURCES].sort())
  })
})

describe('why somebody is linked (#1413)', () => {
  it.each<[PersonLink['source'], string | null, string[], string]>([
    ['fbcyl', 'name+club', ['DELTA'], 'mismo nombre y un club en común (DELTA)'],
    ['fbcyl', 'name+birth', ['ANA', 'PRUEBA', 'UNO'], 'mismo nombre completo, y su edad encaja con la categoría en la que juega'],          // FBCYL says no birth: this is not «the same date»
    ['fbcyl', 'name+partner', ['CB DELTA', 'CB ALFA'], 'mismo nombre, y sus clubes tienen más jugadores en común (CB DELTA y CB ALFA)'],
    ['fbcyl', 'name+unique', ['PRUEBA', 'UNO'], 'mismo nombre, con unos apellidos que no tiene nadie más (PRUEBA y UNO)'],
    ['fiba', 'birth+name', ['ANA', 'PRUEBA', 'UNO'], 'misma fecha de nacimiento y el nombre en común (ANA, PRUEBA y UNO)'],
    ['acb', 'birth+name', ['PRUEBA'], 'misma fecha de nacimiento y el nombre en común (PRUEBA)'],
    ['ncaa', 'name+origin+age', ['name', 'country', 'age', 'continuity'], 'coinciden nombre, país, edad y continuidad de temporadas'],
    ['feb', 'name+birth', [], 'mismo nombre completo y misma fecha de nacimiento en FEB'],
    ['feb', 'name+team', [], 'el mismo nombre, entero o abreviado, en el mismo equipo y la misma temporada'],
    ['feb', 'kept', [], 'era de esta persona cuando el administrador separó otro de sus ids'],
    ['fiba', 'staff', [], 'lo decidió el administrador del proyecto'],
    ['feb', 'staff', [], 'lo decidió el administrador del proyecto'],
    ['fbcyl', 'a rule of tomorrow', ['X'], 'por una regla automática'],
    ['fbcyl', null, [], 'por una regla automática'],
  ])('%s, %s, %j: «%s»', (source, method, shared, said) => {
    expect(whyLinked({ source, method, shared })).toBe(said)
  })
})
