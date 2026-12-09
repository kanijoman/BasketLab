import { useEffect, useRef, useState } from 'react'
import { getInstalledVersion, type AppVersion } from './appInfo'
import type { PlayUpdateDeps } from './usePlayUpdate'

/** Everything the version and the update notice touch from the outside (injected in tests). The app is distributed through Google Play only (#1283): there is no other channel to ask. */
export interface AppUpdateDeps {
  getInstalled: () => Promise<AppVersion>
  /** The check of Google Play for the build of the store (issue #1043); the default talks to Play through its plugin. */
  play?: PlayUpdateDeps
}

export const DEFAULT_UPDATE_DEPS: AppUpdateDeps = { getInstalled: () => getInstalledVersion() }

/** The installed version (null until the device has said). */
export function useInstalledVersion(deps: AppUpdateDeps = DEFAULT_UPDATE_DEPS): AppVersion | null {
  const depsRef = useRef(deps)
  const [installed, setInstalled] = useState<AppVersion | null>(null)
  useEffect(() => {
    let alive = true
    void depsRef.current.getInstalled().then(version => { if (alive) setInstalled(version) })
    return () => { alive = false }
  }, [])
  return installed
}
