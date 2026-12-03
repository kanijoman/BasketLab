// The Web Worker of the simulation of the league (#1143): 10,000 seasons off the main thread, so the page keeps answering. See `seasonSimWorkerCore`.
import { answer, type SimRequest } from './seasonSimWorkerCore'

self.onmessage = (event: MessageEvent<SimRequest>) => {
  ;(self as unknown as { postMessage: (message: unknown) => void }).postMessage(answer(event.data))
}
