// What the worker of the simulation does (#1143), apart from the worker itself so that it can be tested: the model of the inputs and the simulation of its calendar, seeded as the page does (with the name of the
// competition), so the result is the one the main thread would give.
import { groupCalendar } from './groups'
import { modelOf, type ModelInputs } from './modelOf'
import { simulateSeason, type SeasonSim } from './seasonSim'

/** `group`: the group of a FIBA competition to play (#1233); the model is still that of every result. */
export interface SimRequest { id: number; inputs: ModelInputs; group?: string | null }
export type SimAnswer = { id: number; sim: SeasonSim } | { id: number; error: string }

export const simulateFromInputs = (inputs: ModelInputs, group: string | null = null): SeasonSim => simulateSeason(modelOf(inputs), groupCalendar(inputs.calendar!, group))

/** The answer to a request: the simulation, or the error (the page then computes it itself). */
export function answer(request: SimRequest): SimAnswer {
  try {
    return { id: request.id, sim: simulateFromInputs(request.inputs, request.group ?? null) }
  } catch (error) {
    return { id: request.id, error: error instanceof Error ? error.message : String(error) }
  }
}
