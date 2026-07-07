/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Space Grotesk"', "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ['"IBM Plex Sans"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        // "Query console" identity in a soft, eye-soothing multi-hue palette.
        paper: "#EEEDE6", // warm oat workspace
        surface: "#F8F7F2", // raised panels
        ink: "#2B303B", // soft dark slate (gentler than pure black)
        "ink-soft": "#6A7180", // secondary text
        line: "#DEDCD2", // hairline rules
        accent: "#5B66D6", // soothing periwinkle-indigo (primary)
        teal: "#3FA8A0", // retrieval / step one
        data: "#4F9D7E", // soft sage-emerald (results / scores)
        amber: "#D79B5B", // warm sand (execute / highlights)
        rose: "#CC7E96", // muted rose (accent variety)
        machine: "#262B38", // deep soft slate-blue terminal pane
        danger: "#C0584C", // muted clay red
      },
      borderRadius: {
        DEFAULT: "5px",
      },
      letterSpacing: {
        eyebrow: "0.18em",
      },
    },
  },
  plugins: [],
};
