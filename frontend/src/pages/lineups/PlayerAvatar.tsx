/** The players of a line-up, each a small circle with the photo or the initials (`LineupsPage`). */
import { useState } from 'react'
import { EXPORT_HIDE_ATTR, EXPORT_ONLY_ATTR } from '@/lib/exportDom'

/** Deterministic hue (0-360) derived from a player name string. */
function nameHue(name: string): number {
  let h = 0
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) & 0xffff
  return h % 360
}

/** Extract 2-letter initials from a player name.
 *  Handles "SURNAME, NAME" (FBCYL) and "Name Surname" (FEB) formats. */
function initials(name: string): string {
  if (!name || name.startsWith('Player ')) return '?'
  const commaIdx = name.indexOf(',')
  if (commaIdx !== -1) {
    // "APELLIDO [APELLIDO2], NOMBRE [NOMBRE2]"
    const given  = name.slice(commaIdx + 1).trim()
    const family = name.slice(0, commaIdx).trim()
    return ((given[0] ?? '') + (family[0] ?? '')).toUpperCase()
  }
  // Space-separated "Nombre Apellido"
  const parts = name.trim().split(/\s+/)
  return ((parts[0]?.[0] ?? '') + (parts[parts.length - 1]?.[0] ?? '')).toUpperCase()
}

/** Circular initials chip. `exportOnly` chips are hidden on screen and revealed in exports. */
function InitialsChip({ name, exportOnly = false }: { name: string; exportOnly?: boolean }) {
  return (
    <span
      title={name}
      {...(exportOnly ? { [EXPORT_ONLY_ATTR]: '' } : {})}
      className="items-center justify-center rounded-full text-white font-semibold select-none cursor-default flex-shrink-0"
      style={{
        display: exportOnly ? 'none' : 'inline-flex',
        width: 28, height: 28, fontSize: 10,
        background: `hsl(${nameHue(name)},55%,45%)`,
        border: '2px solid rgb(var(--surface-rgb) / 0.4)',
      }}
    >
      {initials(name)}
    </span>
  )
}

/** Small circular avatar chip: shows player photo with initials fallback + name tooltip.
 *  Photos come from a cross-origin CDN and cannot be rasterised by html2canvas, so
 *  a hidden initials chip is rendered next to the photo and swapped in on export. */
export default function PlayerAvatar({ name, photoUrl }: { name: string; photoUrl?: string }) {
  const [imgFailed, setImgFailed] = useState(false)

  if (photoUrl && !imgFailed) {
    return (
      <>
        <span
          title={name}
          {...{ [EXPORT_HIDE_ATTR]: '' }}
          className="inline-flex items-center justify-center rounded-full overflow-hidden flex-shrink-0 cursor-default border-2 border-line"
          style={{ width: 28, height: 28 }}
        >
          <img
            src={photoUrl}
            alt={name}
            className="w-full h-full object-cover"
            onError={() => setImgFailed(true)}
          />
        </span>
        <InitialsChip name={name} exportOnly />
      </>
    )
  }

  return <InitialsChip name={name} />
}
