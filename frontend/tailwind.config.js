const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      // Values live in src/index.css, once per theme.
      colors: Object.fromEntries(
        ['ground', 'panel', 'sunken', 'line', 'ink', 'muted', 'accent', 'on-accent', 'rail', 'rail-ink', 'rail-muted', 'ok', 'warn', 'crit', 'info', 'series-1', 'series-2']
          .map((name) => [name, token(name)]),
      ),
      fontFamily: { sans: ['"Schibsted Grotesk Variable"', 'system-ui', 'sans-serif'] },
    },
  },
  plugins: [],
};
