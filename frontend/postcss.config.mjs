// Tailwind v4 is a PostCSS plugin; without this file the @import in globals.css is copied
// through untouched and every utility class silently does nothing.
const config = {
  plugins: {
    "@tailwindcss/postcss": {},
  },
};

export default config;
