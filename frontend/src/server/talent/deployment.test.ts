// @vitest-environment node
/** The function of Talent as Vercel serves it (#1397). The other tests call the handler, and in production no request got to it: the page of the app answered every route, one of two segments had no function and the
 *  function itself did not start. */
import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'

const ROOT = join(__dirname, '..', '..', '..')
const { rewrites, regions = [] } = JSON.parse(readFileSync(join(ROOT, 'vercel.json'), 'utf8')) as { rewrites: Array<{ source: string; destination: string }>; regions?: string[] }

/** Where Vercel sends an address that is no file: to the first rewrite that matches (`:name*` is the rest of the path, as in path-to-regexp) or, with none, to its own 404. */
function destination(path: string): string {
  for (const rule of rewrites) {
    const match = new RegExp(`^${rule.source.replace(/\/:(\w+)\*/g, '(?:/(?<$1>.+))?')}$`).exec(path)
    if (match) return rule.destination.replace(/:(\w+)\*/g, (_, name: string) => match.groups?.[name] ?? '')
  }
  return '404'
}

describe('the function of Talent in Vercel (#1397)', () => {
  it.each([
    ['/api/talent/session', '/api/talent?path=session'],
    ['/api/talent/members/0b6f0c1e', '/api/talent?path=members/0b6f0c1e'],
    ['/api/talent/clubs/0b6f0c1e/invitations/7d2a', '/api/talent?path=clubs/0b6f0c1e/invitations/7d2a'],
    ['/', '/index.html'],
    ['/jugador/feb%3A10100', '/index.html'],
    ['/candidatos/informe', '/index.html'],
    ['/api/another', '404'],
  ])('%s goes to %s', (path, to) => { expect(destination(path)).toBe(to) })

  it('runs in the EU, as its database does: with no region Vercel runs it in the United States (#1379)', () => {
    expect(regions).toHaveLength(1)                                                           // the free plan takes a single one
    expect(['arn1', 'cdg1', 'dub1', 'fra1']).toContain(regions[0])
  })

  it('is one file with a plain name: outside Next.js `[...path]` takes a single segment, and the rewrites go before it', () => {
    expect(readdirSync(join(ROOT, 'api'), { recursive: true })).toEqual(['talent.ts'])
  })

  it('starts in Node with each file compiled on its own, as Vercel does it; without configuration it answers 404', () => {
    const dir = mkdtempSync(join(ROOT, 'node_modules', '.talent-function-'))                  // inside `node_modules`, so that it finds the dependencies
    try {
      for (const folder of ['api', 'src/server']) {
        for (const file of (readdirSync(join(ROOT, folder), { recursive: true }) as string[]).filter(f => f.endsWith('.ts') && !f.endsWith('.test.ts'))) {
          const compiled = ts.transpileModule(readFileSync(join(ROOT, folder, file), 'utf8'), { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
          const out = join(dir, folder, file.replace(/\.ts$/, '.js'))
          mkdirSync(dirname(out), { recursive: true })
          writeFileSync(out, compiled)
        }
      }
      writeFileSync(join(dir, 'package.json'), '{"type": "module"}')
      writeFileSync(join(dir, 'ask.js'), "import { GET } from './api/talent.js'\nprocess.stdout.write(String((await GET(new Request('https://talent.example/api/talent/session'))).status))\n")
      const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(GOOGLE_|SESSION_|DATABASE_|TALENT_|NODE_OPTIONS)/.test(name)))
      expect(execFileSync(process.execPath, ['ask.js'], { cwd: dir, env, encoding: 'utf8' })).toBe('404')
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  })
})
