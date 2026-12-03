// The simulation of the league for a page (#850, #1143): 10,000 seasons take a few hundred milliseconds on a desktop and several times that on a phone, so they are made in a Web Worker and the page keeps
// answering (it shows a spinner meanwhile); again only when the model or the calendar change, and an answer to a request that is no longer the current one is thrown away. Where there is no `Worker`
// (the tests, an old browser) or it fails, the page computes it itself after drawing, as it always did.
import { useEffect, useState } from 'react'
import type { ForecastInputs } from './inputs'
import type { Calendar } from '@/webdata/calendar'
import { modelInputsOf } from './modelOf'
import type { ForecastModel } from './pool'
import { simulateSeason, type SeasonSim } from './seasonSim'
import type { SimAnswer } from './seasonSimWorkerCore'

let requests = 0

export function useSeasonSim(model: ForecastModel | null, calendar: Calendar | null, inputs: ForecastInputs | null = null): SeasonSim | null {
  const [done, setDone] = useState<{ model: ForecastModel; calendar: Calendar; sim: SeasonSim } | null>(null)
  useEffect(() => {
    if (!model || !calendar) return
    let live = true
    let worker: Worker | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    const inPage = () => {
      worker?.terminate()
      worker = null
      timer = setTimeout(() => { if (live) setDone({ model, calendar, sim: simulateSeason(model, calendar) }) }, 0)
    }
    if (!inputs || typeof Worker === 'undefined') {
      inPage()
    } else {
      const id = ++requests
      try {
        worker = new Worker(new URL('./seasonSim.worker.ts', import.meta.url), { type: 'module' })
        worker.onmessage = (event: MessageEvent<SimAnswer>) => {
          if (!live || event.data.id !== id) return
          if ('error' in event.data) { inPage(); return }
          setDone({ model, calendar, sim: event.data.sim })
          worker?.terminate()
          worker = null
        }
        worker.onerror = () => { if (live) inPage() }
        worker.postMessage({ id, inputs: modelInputsOf(inputs) })
      } catch {
        inPage()
      }
    }
    return () => { live = false; clearTimeout(timer); worker?.terminate() }
  }, [model, calendar, inputs])
  return done && done.model === model && done.calendar === calendar ? done.sim : null
}
