export interface SubjectColorPair {
  hue: number;
  lecture: string; // Deeper readable tint for lectures (#RRGGBB)
  lab: string;     // Lighter matching tint for labs (#RRGGBB)
  accent: string;  // Matching accent border/dot color (#RRGGBB)
}

// 36 maximally spaced hues avoiding Break yellow (52..68) and Header magenta (310..332)
export const SUBJECT_BASE_HUES: number[] = [
  210, 142, 26, 268, 182, 348, 92, 236, 40, 162, 290, 12,
  196, 118, 338, 222, 172, 46, 254, 4, 130, 280, 202, 78,
  356, 244, 152, 33, 300, 189, 105, 216, 19, 261, 167, 343,
];

function avoidReservedHue(rawHue: number): number {
  let h = ((rawHue % 360) + 360) % 360;
  // Keep away from Break yellow (#FFFF00)
  if (h >= 52 && h <= 68) {
    h = h < 60 ? 48 : 74;
  }
  // Keep away from Header magenta (#E800A3)
  if (h >= 310 && h <= 332) {
    h = h < 321 ? 304 : 337;
  }
  return h;
}

function hslToHex(h: number, s: number, l: number): string {
  const hue = (((h % 360) + 360) % 360) / 360;
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;

  const channel = (t: number): string => {
    let v = t;
    if (v < 0) v += 1;
    if (v > 1) v -= 1;
    let out: number;
    if (v < 1 / 6) out = p + (q - p) * 6 * v;
    else if (v < 1 / 2) out = q;
    else if (v < 2 / 3) out = p + (q - p) * (2 / 3 - v) * 6;
    else out = p;
    return Math.round(out * 255)
      .toString(16)
      .toUpperCase()
      .padStart(2, '0');
  };

  return `#${channel(hue + 1 / 3)}${channel(hue)}${channel(hue - 1 / 3)}`;
}

/**
 * Generates a unique, visually distinct (lecture, lab, accent) color triple for any index.
 * Indices 0..35 use the curated high-contrast palette; indices >= 36 expand infinitely via
 * golden-angle spacing so large programs/colleges never run out of colors.
 */
export function colorPairForIndex(index: number): SubjectColorPair {
  let hue: number;
  let satBoost = 0;
  if (index < SUBJECT_BASE_HUES.length) {
    hue = SUBJECT_BASE_HUES[index];
  } else {
    const extra = index - SUBJECT_BASE_HUES.length;
    hue = avoidReservedHue(17 + extra * 137.508);
    // Subtle saturation modulation on higher cycles keeps extra subjects separable
    satBoost = extra % 2 === 0 ? 0.08 : -0.10;
  }

  const lecLight = hue >= 38 && hue <= 165 ? 0.72 : 0.75;
  const lecSat = Math.min(0.82, Math.max(0.46, 0.68 + satBoost));
  const labSat = Math.min(0.80, Math.max(0.44, 0.68 + satBoost));
  const accSat = Math.min(0.75, Math.max(0.45, 0.60 + satBoost * 0.5));

  return {
    hue,
    lecture: hslToHex(hue, lecSat, lecLight),
    lab: hslToHex(hue, labSat, 0.91),
    accent: hslToHex(hue, accSat, 0.42),
  };
}

export function normalizeSubjectColorKey(subjectName?: string, subjectId?: string): string {
  const cleanName = (subjectName ?? '').trim().toLowerCase();
  if (cleanName) return cleanName;
  return (subjectId ?? '').trim().toLowerCase() || 'subject';
}

export function buildSubjectColorMap(
  subjects: Array<{ subject_id: string; subject_name?: string }>,
  fallbackKeys: string[] = []
): Map<string, SubjectColorPair> {
  const keySet = new Set<string>();
  for (const s of subjects) {
    keySet.add(normalizeSubjectColorKey(s.subject_name, s.subject_id));
  }
  for (const k of fallbackKeys) {
    const clean = k.trim().toLowerCase();
    if (clean) keySet.add(clean);
  }
  const sortedKeys = Array.from(keySet).sort((a, b) => a.localeCompare(b));
  const map = new Map<string, SubjectColorPair>();
  sortedKeys.forEach((key, idx) => {
    map.set(key, colorPairForIndex(idx));
  });
  return map;
}
