// frontend_next/lib/identicons.ts

// Simple deterministic hash → 32-bit int
function hashString(str: string): number {
  let hash = 2166136261 >>> 0; // FNV-1a basis
  for (let i = 0; i < str.length; i++) {
    hash ^= str.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

// Simple LCG-based RNG: returns [0, 1)
function makeRng(seed: number) {
  let state = seed >>> 0;
  return () => {
    state = (state * 1664525 + 1013904223) >>> 0;
    return state / 0xffffffff;
  };
}

export type ForgeIdenticonVariant = "hexcell" | "packetstorm";

type ForgeIdenticonOptions = {
  size?: number;        // viewBox size (default 100)
  accentColor?: string; // optional override (e.g. team color)
};

/**
 * Public API: generate a ForgeRange identicon SVG string.
 *
 * - `seed` should be something stable like user.id (UUID)
 * - `variant` is "hexcell" or "packetstorm"
 * - `options` lets you tweak size/accent color
 */
export function createForgeIdenticon(
  seed: string,
  variant: ForgeIdenticonVariant = "hexcell",
  options: ForgeIdenticonOptions = {}
): string {
  const size = options.size ?? 100;
  const baseHash = hashString(seed);
  const rng = makeRng(baseHash);

  const accentColor = options.accentColor ?? pickAccentFromHash(baseHash);

  if (variant === "packetstorm") {
    return createPacketStormSvg(size, rng, accentColor);
  }

  // default
  return createHexcellSvg(size, rng, accentColor);
}

// ---------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------

function pickAccentFromHash(hash: number): string {
  // Choose a brand-aligned accent based on hash bits
  const idx = hash % 4;
  switch (idx) {
    case 0:
      return "#1C89FF"; // fr-blue
    case 1:
      return "#FF7A1F"; // fr-orange
    case 2:
      return "#3BA4FF"; // fr-blue-mid
    default:
      return "#FFD285"; // chart-5 highlight
  }
}

// ---------------------------
// HEXCELL SVG
// ---------------------------
function createHexcellSvg(
  size: number,
  rng: () => number,
  accentColor: string
): string {
  const cols = 5;
  const rows = 5;
  const padding = size * 0.1;
  const cellW = (size - padding * 2) / cols;
  const cellH = (size - padding * 2) / rows;

  // Build cells
  const cells: string[] = [];
  for (let y = 0; y < rows; y++) {
    for (let x = 0; x < cols; x++) {
      const cx = padding + x * cellW + cellW / 2;
      const cy = padding + y * cellH + cellH / 2;
      const r = (Math.min(cellW, cellH) / 2) * (0.45 + rng() * 0.2);

      // Randomly decide if this cell is lit
      const active = rng() > 0.4;
      const alpha = active ? 0.85 : 0.18;
      const blur = active ? 4 : 1.5;

      // Slight color jitter around accent
      const hueShift = (rng() - 0.5) * 20; // +/- 10 deg (if using hsl)
      const fill = accentColor; // Keep it simple for now

      cells.push(`
        <g>
          <circle
            cx="${cx.toFixed(2)}"
            cy="${cy.toFixed(2)}"
            r="${r.toFixed(2)}"
            fill="${fill}"
            fill-opacity="${alpha.toFixed(2)}"
          />
          ${
            active
              ? `<circle cx="${cx.toFixed(
                  2
                )}" cy="${cy.toFixed(
                  2
                )}" r="${(r * 0.6).toFixed(
                  2
                )}" fill="${fill}" fill-opacity="0.95"
                  style="filter: drop-shadow(0 0 ${blur}px ${fill});" />`
              : ""
          }
        </g>
      `);
    }
  }

  return `
<svg
  xmlns="http://www.w3.org/2000/svg"
  viewBox="0 0 ${size} ${size}"
  role="img"
  aria-hidden="true"
>
  <defs>
    <linearGradient id="frHexcellBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#050814" />
      <stop offset="50%" stop-color="#0E1525" />
      <stop offset="100%" stop-color="#050814" />
    </linearGradient>
  </defs>
  <rect
    x="0"
    y="0"
    width="${size}"
    height="${size}"
    fill="url(#frHexcellBg)"
  />
  ${cells.join("\n")}
</svg>
  `.trim();
}

// ---------------------------
// PACKETSTORM SVG
// ---------------------------
function createPacketStormSvg(
  size: number,
  rng: () => number,
  accentColor: string
): string {
  const center = size / 2;
  const radiusMin = size * 0.18;
  const radiusMax = size * 0.42;

  const nodeCount = 4 + Math.floor(rng() * 4); // 4–7 outer nodes

  const nodes: { x: number; y: number }[] = [];
  const edges: string[] = [];

  // Generate nodes
  for (let i = 0; i < nodeCount; i++) {
    const angle = rng() * Math.PI * 2;
    const r = radiusMin + (radiusMax - radiusMin) * rng();

    const x = center + Math.cos(angle) * r;
    const y = center + Math.sin(angle) * r;

    nodes.push({ x, y });

    // Edge from center to this node
    edges.push(
      `<line
        x1="${center.toFixed(2)}"
        y1="${center.toFixed(2)}"
        x2="${x.toFixed(2)}"
        y2="${y.toFixed(2)}"
        stroke="${accentColor}"
        stroke-width="${(size * 0.015).toFixed(2)}"
        stroke-opacity="0.65"
      />`
    );
  }

  // Optional cross-links between some outer nodes
  for (let i = 0; i < nodeCount; i++) {
    for (let j = i + 1; j < nodeCount; j++) {
      if (rng() > 0.7) {
        const a = nodes[i];
        const b = nodes[j];
        edges.push(
          `<line
            x1="${a.x.toFixed(2)}"
            y1="${a.y.toFixed(2)}"
            x2="${b.x.toFixed(2)}"
            y2="${b.y.toFixed(2)}"
            stroke="${accentColor}"
            stroke-width="${(size * 0.008).toFixed(2)}"
            stroke-opacity="0.4"
          />`
        );
      }
    }
  }

  // Build node circles
  const nodeCircles: string[] = nodes.map((n) => {
    const rOuter = size * (0.035 + rng() * 0.015);
    const rInner = rOuter * 0.55;
    return `
      <g>
        <circle
          cx="${n.x.toFixed(2)}"
          cy="${n.y.toFixed(2)}"
          r="${rOuter.toFixed(2)}"
          fill="${accentColor}"
          fill-opacity="0.3"
        />
        <circle
          cx="${n.x.toFixed(2)}"
          cy="${n.y.toFixed(2)}"
          r="${rInner.toFixed(2)}"
          fill="${accentColor}"
          fill-opacity="0.9"
        />
      </g>
    `;
  });

  // Center node
  const centerOuter = size * 0.09;
  const centerInner = centerOuter * 0.55;

  const centerNode = `
    <g>
      <circle
        cx="${center.toFixed(2)}"
        cy="${center.toFixed(2)}"
        r="${centerOuter.toFixed(2)}"
        fill="${accentColor}"
        fill-opacity="0.35"
      />
      <circle
        cx="${center.toFixed(2)}"
        cy="${center.toFixed(2)}"
        r="${centerInner.toFixed(2)}"
        fill="${accentColor}"
        fill-opacity="1"
      />
    </g>
  `;

  return `
<svg
  xmlns="http://www.w3.org/2000/svg"
  viewBox="0 0 ${size} ${size}"
  role="img"
  aria-hidden="true"
>
  <defs>
    <radialGradient id="frPacketBg" cx="50%" cy="50%" r="70%">
      <stop offset="0%" stop-color="#050814" />
      <stop offset="60%" stop-color="#0E1525" />
      <stop offset="100%" stop-color="#02040A" />
    </radialGradient>
  </defs>
  <rect
    x="0"
    y="0"
    width="${size}"
    height="${size}"
    fill="url(#frPacketBg)"
  />
  <g>
    ${edges.join("\n")}
    ${centerNode}
    ${nodeCircles.join("\n")}
  </g>
</svg>
  `.trim();
}
