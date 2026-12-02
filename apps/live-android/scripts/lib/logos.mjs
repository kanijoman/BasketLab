// Team crests for the app (issue #230): ids from the FEB calendar of the competitions we follow, images downloaded
// during the build into public/logos/<id>.png. They are NOT committed (club crests in a public repository); a
// failed download only means the app shows the team's initials instead.
import fs from "node:fs";
import path from "node:path";

export const febLogoUrl = (id) => `https://imagenes.feb.es/imagen.aspx?i=${id}&ti=1`;

// FEB serves 500x500 PNGs of up to ~260 KB; the app shows them at 44-48 px, so they are shrunk to 96 px (~5 KB).
const MAX_BYTES = 1_000_000;
const LOGO_PX = 96;

/** Shrinks a crest to a small square PNG (sharp; a build dependency). */
export async function resizeLogo(bytes) {
  const { default: sharp } = await import("sharp");
  const out = await sharp(Buffer.from(bytes))
    .resize(LOGO_PX, LOGO_PX, { fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } })
    .png({ palette: true })
    .toBuffer();
  return new Uint8Array(out);
}

/** Every team id linked from a FEB calendar page (``Equipo.aspx?i=<id>``), once each. */
export function teamIdsFromCalendar(html) {
  const ids = new Set();
  for (const m of String(html).matchAll(/Equipo\.aspx\?i=(\d+)/gi)) ids.add(m[1]);
  return [...ids];
}

/** The crest of every team of a FBCYL group: its calendar (``getAllGamesByGrupWithMatchRecords``) carries a ``logoLocal`` / ``logoVisitant`` url next to the team ids
 *  the stored games use (``idLocalTeam`` is ``teamIdExtern``), issue #514. Once per team. */
export function fbcylLogosFromCalendar(json) {
  const found = new Map();
  for (const round of Object.values(json?.messageData?.rounds ?? {})) {
    for (const match of Object.values(round?.matches ?? {})) {
      for (const [id, url] of [[match.idLocalTeam, match.logoLocal], [match.idVisitorTeam, match.logoVisitant]]) {
        if (id && url && !found.has(String(id))) found.set(String(id), url);
      }
    }
  }
  return [...found].map(([id, url]) => ({ id, url }));
}

/** Downloads the missing logos (ids, or ``{id, url}`` for the ones that do not come from FEB); never throws: returns what was saved, skipped and what failed (and why). */
export async function downloadLogos(ids, outDir, fetchFn = fetch, { resize = async (bytes) => bytes } = {}) {
  fs.mkdirSync(outDir, { recursive: true });
  const result = { saved: 0, skipped: 0, failed: [] };
  for (const item of ids) {
    const id = typeof item === "string" ? item : item.id;
    const url = typeof item === "string" ? febLogoUrl(id) : item.url;
    const target = path.join(outDir, `${id}.png`);
    if (fs.existsSync(target)) {
      result.skipped += 1;
      continue;
    }
    try {
      const response = await fetchFn(url, { headers: { Accept: "image/*" } });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const type = response.headers?.get?.("content-type") ?? "";
      const body = new Uint8Array(await response.arrayBuffer());
      if (body.byteLength > MAX_BYTES) throw new Error("too large");
      if (!type.startsWith("image/")) throw new Error("not an image");
      fs.writeFileSync(target, await resize(body));
      result.saved += 1;
    } catch (error) {
      result.failed.push({ id, reason: error instanceof Error ? error.message : String(error) });
    }
  }
  return result;
}

/** The crests already in `outDir` when the CI says it restored its cache (`LOGOS_CACHED=true`, #1151): then the build asks nothing of FEB. 0 in every other case (a developer's build asks for what is missing). */
export function cachedLogos(outDir, env = process.env) {
  if (env.LOGOS_CACHED !== "true" || !fs.existsSync(outDir)) return 0;
  return fs.readdirSync(outDir).filter((name) => name.endsWith(".png")).length;
}
