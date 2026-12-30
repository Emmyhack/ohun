<!-- Locked design system. Source: llm.txt section 11. Order of authority when tools disagree:
     DESIGN.md, then Astryx, then Hallmark, then 21st.dev. Change this file only on purpose, and log why in DECISIONS.md. -->

# DESIGN.md: Booth, the Ohun design system

## Idea
The script is the interface. Voice artists work from a marked up script on a stand, so the main screen is a page of readable text, not a dashboard of cards. Everything else stays quiet.

**One colour, one meaning.** Yellow marks the word being spoken right now. It appears nowhere else: not on buttons, badges, links or backgrounds. When audio plays, the highlight moves through the script like a pen. That is what people will remember.

## Colour
Tested contrast: body text 14.7 to 1 in light and 15.6 to 1 in dark. Ink on yellow is 11.2 to 1.
* Page: `#EEF1F0` light, `#101816` dark
* Surface: `#FBFCFC` light, `#182220` dark
* Text: `#14201E` light, `#EAF0EE` dark
* Secondary text: `#4A5956` light, `#A3B2AE` dark
* Dividers: `#C9D1CF` light, `#2E3B38` dark. Decoration only.
* Control outlines: `#7A8986` light, `#6F807C` dark
* Primary action: ink `#14201E` light, `#EAF0EE` dark
* Spoken word: `#FFCE1F` with `#14201E` text in both modes
* Error: `#B3261E` light, `#FF9A90` dark
* Success: `#1B6B47` light, `#7FD3A8` dark
* Warning: `#8A5200` light, `#F2B45C` dark

## Type
Noto Sans for the interface and Noto Serif for script text. This choice is functional. Of 31 popular font families checked, most cannot draw Hausa `ɓ ɗ ƙ`, many miss Yoruba `ṣ` or Igbo `ṅ`, and several lack `₦`. The Noto pair draws all of them, including stacked tone marks.
* Display: Noto Sans at 75 percent width, weight 800, tracking `-0.01em`
* Script: Noto Serif, 20px on desktop and 18px on mobile, line height 1.6, at most 60 characters wide
* Interface: 16px, with 14px as the smallest size
* Times and durations: tabular figures

If you change a font, first test this line: `Ẹ káàbọ̀. Ọ̀rẹ́ mi, ṣé dáadáa ni? Ị̀ bịala? Ɓarawo ya ƙi ɗaukar ₦2,500.`

## Theme file
This source was built with Astryx and rendered in Next.js.

```ts
// src/themes/booth/boothTheme.ts
import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral';

export const colorModes = ['light', 'dark'];

export const boothTheme = defineTheme({
  name: 'booth',
  extends: neutralTheme,
  typography: {
    scale: {base: 16, ratio: 1.2},
    body: {family: 'Noto Sans Variable', fallbacks: 'system-ui, sans-serif'},
    heading: {family: 'Noto Sans Variable', fallbacks: 'system-ui, sans-serif'},
  },
  radius: {base: 4, multiplier: 1},
  motion: {tempo: 1, character: 'crisp'},
  tokens: {
    '--color-background-body': ['#EEF1F0', '#101816'],
    '--color-background-surface': ['#FBFCFC', '#182220'],
    '--color-text-primary': ['#14201E', '#EAF0EE'],
    '--color-text-secondary': ['#4A5956', '#A3B2AE'],
    '--color-border': ['#C9D1CF', '#2E3B38'],
    '--color-accent': ['#14201E', '#EAF0EE'],
    '--color-on-accent': ['#FBFCFC', '#101816'],
  },
  localTokens: {
    '--booth-spoken': '#FFCE1F',
    '--booth-on-spoken': '#14201E',
  },
});
```

```js
// src/themes/booth/boothTheme.doc.mjs
/** @type {import('@astryxdesign/cli/authoring').ThemeDoc} */
export default {
  type: 'theme',
  name: 'booth',
  displayName: 'Booth',
  description: 'Voice studio theme. Ink actions, one yellow for the word being spoken.',
  maintained: false,
};
```

```bash
npx astryx theme build src/themes/booth/boothTheme.ts
npx astryx theme add booth
```

```css
/* src/app/globals.css: the layer line must stay first */
@layer reset, theme, base, astryx-base, astryx-theme, components, utilities;
@import "tailwindcss/theme.css" layer(theme);
@import "tailwindcss/preflight.css" layer(base);
@import "@astryxdesign/core/reset.css";
@import "@astryxdesign/core/astryx.css";
@import "@fontsource-variable/noto-sans/wdth.css";
@import "@fontsource-variable/noto-serif/index.css";
@import "@astryxdesign/core/tailwind-theme.css";
@import "tailwindcss/utilities.css" layer(utilities);

html, body { overflow-x: clip; }
.script  { font-family: "Noto Serif Variable", serif; font-size: 1.25rem; line-height: 1.6; max-width: 60ch; }
.display { font-stretch: 75%; font-weight: 800; letter-spacing: -0.01em; }
.spoken  { background: var(--booth-spoken); color: var(--booth-on-spoken); }
```

Wrap the app in `<Theme theme={themes[defaultThemeSlug]}>` inside a client component, importing both values from the generated `src/astryx-themes.ts`. Move the remaining colours above into `localTokens` so no component holds a raw colour.

## Avoid
Purple gradients, glowing orbs, fake waveforms, robot or microphone clip art, cards inside cards, small capitals above headings, emoji as icons, glass blur, and three equal feature boxes.

## Motion
* The highlight moves word by word with the audio. It is the only motion that calls for attention.
* Other feedback takes 120 to 200 ms and only uses transform and opacity.
* With reduced motion on, the highlight jumps from word to word and nothing else moves.
