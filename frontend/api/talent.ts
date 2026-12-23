// The only function of Talent (#987): every `/api/talent/*` route goes through the handler of `src/server/talent`. `vercel.json` sends them all to this one file with a plain name: outside Next.js a `[...path].ts` takes a
// single segment and comes after the rewrites, so the page of the app answered every route (#1397). What runs here imports with the extension: Vercel compiles each file on its own and Node does not guess it. Without the
// environment variables of Talent (Google, session secret, database) it answers 404 to everything, so the same folder in the project of Analytics exposes nothing. Methods of the web-standard signature of Vercel.
import { productionDeps } from '../src/server/talent/production.js'
import { handleTalent } from '../src/server/talent/routes.js'

async function handler(request: Request): Promise<Response> {
  const production = productionDeps()
  if (production) await production.ready
  return handleTalent(request, production?.deps ?? null)
}

export { handler as GET, handler as POST, handler as PATCH, handler as DELETE }
