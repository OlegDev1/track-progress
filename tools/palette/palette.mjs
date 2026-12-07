// Generates the color tokens for app/index.html (the :root block).
// 1) Material 3 scheme (TonalSpot variant, as on Pixel) from one seed color.
// 2) Mood scale 1–5 (--r1…--r5): chart dot, "on" color, container, text on container, face icon.
//
// Run:  cd tools/palette && npm install && npm run palette            (default seed)
//       npm run palette -- '#6750A4'                                  (another seed)
// Paste the output into :root in app/index.html in place of the matching lines.
import { argbFromHex, hexFromArgb, Hct, SchemeTonalSpot, MaterialDynamicColors as M, TonalPalette } from '@material/material-color-utilities';

const SEED = process.argv[2] || '#4F63AE';
const seed = Hct.fromInt(argbFromHex(SEED));
const L = new SchemeTonalSpot(seed, false, 0), D = new SchemeTonalSpot(seed, true, 0);
const hex = a => hexFromArgb(a);
const ld = (a, b) => (a === b ? a : `light-dark(${a},${b})`);

// CSS variable name → Material role
const ROLES = {
  'md-primary': 'primary', 'md-on-primary': 'onPrimary',
  'md-primary-container': 'primaryContainer', 'md-on-primary-container': 'onPrimaryContainer',
  'md-secondary-container': 'secondaryContainer', 'md-on-secondary-container': 'onSecondaryContainer',
  'md-tertiary-container': 'tertiaryContainer', 'md-on-tertiary-container': 'onTertiaryContainer',
  'md-error': 'error', 'md-error-container': 'errorContainer', 'md-on-error-container': 'onErrorContainer',
  'md-surface': 'surface', 'md-on-surface': 'onSurface', 'md-on-surface-variant': 'onSurfaceVariant',
  'md-sc-lowest': 'surfaceContainerLowest', 'md-sc-low': 'surfaceContainerLow', 'md-sc': 'surfaceContainer',
  'md-sc-high': 'surfaceContainerHigh', 'md-sc-highest': 'surfaceContainerHighest',
  'md-outline': 'outline', 'md-outline-variant': 'outlineVariant',
  'md-inverse-surface': 'inverseSurface', 'md-inverse-on-surface': 'inverseOnSurface', 'md-inverse-primary': 'inversePrimary',
};
const out = ['/* Material 3, TonalSpot, seed ' + SEED + ' */'];
for (const [name, role] of Object.entries(ROLES)) out.push(`--${name}:${ld(hex(M[role].getArgb(L)), hex(M[role].getArgb(D)))};`);

// Mood scale. Base colors are hand-picked (cold blue → neutral → warm amber) and NOT harmonized with the
// seed: harmonizing made 1 and 2 nearly identical.
// Each: [light-theme dot hex, container override (HCT) or null, light-theme face icon color (hue, chroma, tone)]
const MOOD = [
  ['#4F63AE', { light: [275, 44, 85], dark: [275, 40, 32] }, [275, 45, 42]],
  ['#8392C6', { light: [273, 18, 92], dark: [273, 16, 28] }, [273, 36, 52]],
  ['#A9A598', null, [104, 8, 48]],
  ['#DDB15A', null, [83, 45, 56]],
  ['#EC8D4E', null, [50, 50, 54]],
];
const tone = (h, c, t) => hex(TonalPalette.fromHueAndChroma(h, c).tone(t));
out.push('/* mood scale 1–5 */');
MOOD.forEach(([base, contOverride, iconSpec], i) => {
  const n = i + 1, c = Hct.fromInt(argbFromHex(base)), T = Math.round(c.tone);
  const pal = TonalPalette.fromHueAndChroma(c.hue, Math.max(c.chroma, 6));
  const cont = TonalPalette.fromHueAndChroma(c.hue, Math.min(Math.max(c.chroma, 8), 40));
  const dot = ld(base.toLowerCase(), hex(pal.tone(Math.max(T, 66))));
  const on = ld(T < 60 ? '#fff' : hex(pal.tone(10)), hex(pal.tone(10)));
  const cl = contOverride ? tone(...contOverride.light) : hex(cont.tone(90));
  const cd = contOverride ? tone(...contOverride.dark) : hex(cont.tone(30));
  const onc = [hex(cont.tone(10)), hex(cont.tone(90))];
  out.push(`--r${n}:${dot};--on-r${n}:${on};--r${n}c:${ld(cl, cd)};--on-r${n}c:${ld(...onc)};`);
  out.push(`--r${n}i:${ld(tone(...iconSpec), onc[1])};`);
});
console.log(out.join('\n'));
