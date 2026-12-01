/**
 * FibaCourtSVG — official FIBA half-court rendered in SVG.
 *
 * Dimensions follow FIBA 2020 rules, scale factor 30 px / metre.
 * The court is drawn with the basket at the BOTTOM (baseline) and
 * half-court line at the TOP, matching the standard shot-chart orientation.
 *
 * Props
 * -----
 * zones          – Optional array of zone stats for heatmap overlay.
 *                  Each entry has `zone`, `fga`, `fgm`, `fg_pct`.
 * onZoneClick    – Called with the zone key when a heatmap bubble is clicked.
 * highlightZone  – Key of the zone to highlight with a ring.
 * width / height – Override the default SVG size (default: 450 × 420).
 * court          – The lines of the source of the competition (`courtOf`, #1223): FIBA's by default.
 */
import { useMemo, type ReactNode, type RefObject } from 'react'
import type { ShotZoneData, ShotRawData } from '@/api/client'
import { useChartTheme, type ChartTheme } from '@/lib/chartTheme'
import { RATING_LABEL, ratingColor, zoneColours } from '@/lib/zoneRating'
import engineZones from '@/lib/engineZones.json'
import { FIBA_COURT, type Court } from '@/lib/courts'

// ---------------------------------------------------------------------------
// Court geometry (all measurements in SVG pixels, 1 px = 1/30 m)
// ---------------------------------------------------------------------------
const S = 30                    // scale: 30 px = 1 m

const CW   = 15 * S             // 450 — court width
const CH   = 14 * S             // 420 — court height (half court)
const BX   = 7.5 * S            // 225 — basket centre x
const BY   = (14 - 1.575) * S   // 373.25 — basket centre y in SVG
const BBY  = (14 - 1.2) * S     // 384 — backboard y
const RR   = 1.25 * S           // 37.5 — restricted area radius
const KT   = (14 - 5.8) * S    // 246   — key top y
const FTR  = 1.8 * S            // 54    — free-throw circle radius

/** The lines of the court of a source in SVG pixels (FIBA: the key from 151.5 to 298.5, the corners at 27 and 423, the arc of 202.5 that meets them at ≈ 330.3). */
function courtLines(court: Court) {
  const breakY = 1.575 + Math.sqrt(court.threeRadius ** 2 - court.cornerX ** 2)        // where the straight side of the three meets the arc, in metres from the baseline
  return {
    KL: (7.5 - court.keyHalfWidth) * S, KR: (7.5 + court.keyHalfWidth) * S,
    CL: (7.5 - court.cornerX) * S, CR: (7.5 + court.cornerX) * S, TR: court.threeRadius * S, BRK: (14 - breakY) * S,
  }
}

// ---------------------------------------------------------------------------
// Zone metadata: bubble centre in SVG pixels
// ---------------------------------------------------------------------------
type ZoneCentre = { x: number; y: number; label: string }

/** The zones of the engine (`live_core.zones`: what the app and the scouting reports say, issue #452). Their anchors are in metres in `lib/engineZones.json`, chosen by hand (the zones are
 *  rings and columns: a centroid is often outside the zone) and checked against the classifier by `tests/test_zone_anchors.py`. */
const ENGINE_CENTERS: Record<string, ZoneCentre> = Object.fromEntries(
  Object.entries(engineZones).map(([zone, a]) => [zone, { x: a.x * S, y: (14 - a.y) * S, label: a.label }]),
)

export const ZONE_CENTERS: Record<string, ZoneCentre> = ENGINE_CENTERS

// ---------------------------------------------------------------------------
// Colour helpers
// ---------------------------------------------------------------------------

/** Compute bubble radius based on shot volume. */
function bubbleRadius(fga: number, maxFga: number): number {
  if (maxFga === 0) return 12
  const min = 10, max = 36
  return min + ((fga / maxFga) ** 0.5) * (max - min)
}

// ---------------------------------------------------------------------------
// Props & component
// ---------------------------------------------------------------------------

interface Props {
  zones?: ShotZoneData[]
  onZoneClick?: (zone: string) => void
  highlightZone?: string | null
  width?: number
  height?: number
  svgRef?: RefObject<SVGSVGElement>
  /** Visualization layer: 'zones' (default), 'scatter', or 'heatmap'. */
  vizMode?: 'zones' | 'scatter' | 'heatmap'
  /** Individual shot records used for scatter / heatmap modes. */
  rawShots?: ShotRawData[]
  /** The colours to draw with instead of the theme in use (the DOCX is printed on white paper whatever the screen shows, issue #717). */
  theme?: ChartTheme
  /** Extra marks drawn over the court (a page's own bubbles); the coordinates are those of `ZONE_CENTERS`. */
  children?: ReactNode
  /** The lines of the source of the competition (`courtOf`, #1223): FIBA's when not given. */
  court?: Court
}

const LINE_W = 2

export default function FibaCourtSVG({
  zones,
  onZoneClick,
  highlightZone,
  width = CW,
  height = CH,
  svgRef,
  vizMode = 'zones',
  rawShots,
  theme: given,
  children,
  court = FIBA_COURT,
}: Props) {
  const { KL, KR, CL, CR, TR, BRK } = courtLines(court)
  // Every colour is a token of the theme in use (issue #196): the court is the page's, light or dark, and an export copies what is drawn
  const screenTheme = useChartTheme()
  const theme = given ?? screenTheme
  const line = theme.axis
  const [heatHot, heatCool] = [theme.series[0], theme.series[1]]
  // Normalise zone data keyed by zone id
  const zoneMap = useMemo(() => {
    const m: Record<string, ShotZoneData> = {}
    zones?.forEach(z => { m[z.zone] = z })
    return m
  }, [zones])

  const maxFga = useMemo(() =>
    Math.max(1, ...Object.values(zoneMap).map(z => z.fga)),
  [zoneMap])

  return (
    <svg
      ref={svgRef}
      viewBox={`0 0 ${CW} ${CH}`}
      width={width}
      height={height}
      className="select-none max-w-full h-auto"          // the court shrinks with the phone (viewBox keeps its shape, #191)
      style={{ background: theme.floor }}
    >
      {/* Half-court line */}
      <line x1={0} y1={0} x2={CW} y2={0} stroke={line} strokeWidth={LINE_W} />
      {/* Side lines */}
      <line x1={0}  y1={0} x2={0}  y2={CH} stroke={line} strokeWidth={LINE_W} />
      <line x1={CW} y1={0} x2={CW} y2={CH} stroke={line} strokeWidth={LINE_W} />
      {/* Baseline */}
      <line x1={0} y1={CH} x2={CW} y2={CH} stroke={line} strokeWidth={LINE_W} />

      {/* Key (paint rectangle) */}
      <rect data-court-lane="true" x={KL} y={KT} width={KR - KL} height={CH - KT}
        fill={heatCool} fillOpacity={0.08} stroke={line} strokeWidth={LINE_W} />

      {/* Free-throw semi-circles — centred on basket x with correct radius */}
      {/* Top half (solid) — faces midcourt */}
      <path
        d={`M ${BX - FTR},${KT} A ${FTR},${FTR} 0 0,1 ${BX + FTR},${KT}`}
        fill="none" stroke={line} strokeWidth={LINE_W}
      />
      {/* Bottom half (dashed) — faces basket */}
      <path
        d={`M ${BX - FTR},${KT} A ${FTR},${FTR} 0 0,0 ${BX + FTR},${KT}`}
        fill="none" stroke={line} strokeWidth={LINE_W} strokeDasharray="5,4"
      />

      {/* 3-point line */}
      {/* Left straight segment */}
      <line x1={CL} y1={CH} x2={CL} y2={BRK} stroke={line} strokeWidth={LINE_W} />
      {/* Right straight segment */}
      <line x1={CR} y1={CH} x2={CR} y2={BRK} stroke={line} strokeWidth={LINE_W} />
      {/* Arc from left break to right break */}
      <path
        d={`M ${CL},${BRK} A ${TR},${TR} 0 0,1 ${CR},${BRK}`}
        fill="none" stroke={line} strokeWidth={LINE_W}
      />

      {/* Restricted area */}
      {/* Left vertical line: arc end down to baseline */}
      <line x1={BX - RR} y1={BY} x2={BX - RR} y2={CH} stroke={line} strokeWidth={LINE_W} />
      {/* Arc — semicircle open toward baseline (curving toward midcourt) */}
      <path
        d={`M ${BX - RR},${BY} A ${RR},${RR} 0 0,1 ${BX + RR},${BY}`}
        fill="none" stroke={line} strokeWidth={LINE_W}
      />
      {/* Right vertical line: arc end down to baseline */}
      <line x1={BX + RR} y1={BY} x2={BX + RR} y2={CH} stroke={line} strokeWidth={LINE_W} />

      {/* Backboard */}
      <line x1={BX - 27} y1={BBY} x2={BX + 27} y2={BBY} stroke={line} strokeWidth={LINE_W + 1} />

      {/* Hoop */}
      <circle cx={BX} cy={BY} r={6.75} fill="none" stroke={heatHot} strokeWidth={2} />

      {/* ── Heatmap overlay — two layers (wide cool, tight hot) of translucent dots: they add up where shots pile up, on a light or a dark floor ── */}
      {vizMode === 'heatmap' && rawShots && rawShots.length > 0 && (
        <>
          <defs>
            {/* Wide spread: reveals density shape across the court */}
            <filter id="heat-wide" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="22" />
            </filter>
            {/* Tight: concentrates heat on the exact hotspots */}
            <filter id="heat-tight" x="-15%" y="-15%" width="130%" height="130%">
              <feGaussianBlur stdDeviation="9" />
            </filter>
          </defs>
          {/* Cool layer — blue, wide, shows general density shape */}
          <g filter="url(#heat-wide)">
            {rawShots.map((s, i) => (
              <circle key={`hw${i}`} cx={s.x * S} cy={(14 - s.y) * S} r={20}
                fill={heatCool} fillOpacity={0.22} />
            ))}
          </g>
          {/* Hot layer — orange/yellow, tight, marks high-density spots */}
          <g filter="url(#heat-tight)">
            {rawShots.map((s, i) => (
              <circle key={`hh${i}`} cx={s.x * S} cy={(14 - s.y) * S} r={15}
                fill={heatHot} fillOpacity={0.32} />
            ))}
          </g>
        </>
      )}

      {/* ── Scatter overlay (individual shot dots) ── */}
      {vizMode === 'scatter' && rawShots && rawShots.length > 0 &&
        rawShots.map((s, i) => (
          <circle
            key={i}
            cx={s.x * S}
            cy={(14 - s.y) * S}
            r={4}
            fill={s.made ? theme.ok : theme.bad}
            fillOpacity={0.65}
          />
        ))
      }

      {/* ── Zone heatmap bubbles — only in 'zones' mode ── */}
      {vizMode === 'zones' && zones && zones.length > 0 && Object.entries(ZONE_CENTERS).map(([zoneKey, center]) => {
        const zData = zoneMap[zoneKey]
        if (!zData || zData.fga === 0) return null

        const r  = bubbleRadius(zData.fga, maxFga)
        const color = ratingColor(zData.rating, theme)
        const isHighlighted = highlightZone === zoneKey

        return (
          <g key={zoneKey}
            data-zone={zoneKey}
            data-low-sample={zData.low_sample ? 'true' : undefined}
            onClick={() => onZoneClick?.(zoneKey)}
            className={onZoneClick ? 'cursor-pointer' : ''}
          >
            <circle
              cx={center.x} cy={center.y} r={r}
              fill={color} fillOpacity={zData.low_sample ? 0.5 : 0.82}
              strokeDasharray={zData.low_sample ? '3 2' : undefined}
              stroke={isHighlighted ? theme.text : theme.floor}
              strokeWidth={isHighlighted ? 2.5 : 1}
            />
            <text x={center.x} y={center.y - 4} textAnchor="middle" fill={theme.onData}
              fontSize={11} fontWeight="bold">
              {zData.fg_pct.toFixed(0)}%
            </text>
            <text x={center.x} y={center.y + 9} textAnchor="middle" fill={theme.onData} fillOpacity={0.8}
              fontSize={9}>
              {zData.fga}T
            </text>
          </g>
        )
      })}

      {/* Legend: rating against the league average of each zone */}
      {vizMode === 'zones' && zones && zones.length > 0 && (
        <g fontSize={9} fill={theme.axis}>
          {(['above', 'average', 'below'] as const).map((k, i) => (
            <g key={k} transform={`translate(${8 + i * 142}, 14)`}>
              <circle cx={4} cy={0} r={4} fill={zoneColours(theme)[k]} />
              <text x={12} y={3}>{RATING_LABEL[k]}</text>
            </g>
          ))}
        </g>
      )}

      {/* Empty-state zone placeholders — only in 'zones' mode when no data */}
      {vizMode === 'zones' && (!zones || zones.length === 0) && Object.entries(ENGINE_CENTERS).map(([key, c]) => (
        <circle key={key} cx={c.x} cy={c.y} r={10}
          fill={theme.axis} fillOpacity={0.08} stroke={theme.axis} strokeOpacity={0.2} strokeWidth={1}
        />
      ))}
      {children}
    </svg>
  )
}
