import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral';

export const colorModes = ['light', 'dark'];

// Section 11 of llm.txt. Values are [light, dark]. Yellow is only ever the spoken word.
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
    // The remaining section 11 colours, mapped to the semantic tokens components already use.
    '--color-border-control': ['#7A8986', '#6F807C'],
    '--color-error': ['#B3261E', '#FF9A90'],
    '--color-text-error': ['#B3261E', '#FF9A90'],
    '--color-icon-error': ['#B3261E', '#FF9A90'],
    '--color-border-error': ['#B3261E', '#FF9A90'],
    '--color-success': ['#1B6B47', '#7FD3A8'],
    '--color-text-success': ['#1B6B47', '#7FD3A8'],
    '--color-icon-success': ['#1B6B47', '#7FD3A8'],
    '--color-border-success': ['#1B6B47', '#7FD3A8'],
    '--color-warning': ['#8A5200', '#F2B45C'],
    '--color-text-warning': ['#8A5200', '#F2B45C'],
    '--color-icon-warning': ['#8A5200', '#F2B45C'],
    '--color-border-warning': ['#8A5200', '#F2B45C'],
  },
  localTokens: {
    '--booth-spoken': '#FFCE1F',
    '--booth-on-spoken': '#14201E',
  },
});
