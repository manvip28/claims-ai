import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#F7F7F5",
        surface: "#FFFFFF",
        borderSubtle: "#E4E4E0",
        ink: {
          DEFAULT: "#18181B",
          muted: "#52525B",
          faint: "#71717A",
        },
        sage: {
          bg: "#EAF5EF",
          border: "#BBDCCB",
          text: "#14532D",
        },
        ochre: {
          bg: "#FEF4E2",
          border: "#F5D9A6",
          text: "#7C4A03",
        },
        rose: {
          bg: "#FCEBEC",
          border: "#F4C2C7",
          text: "#881337",
        },
        teal: {
          bg: "#E7F3F2",
          border: "#B7D9D6",
          accent: "#0F5C57",
          hover: "#0B4642",
        },
        sky: {
          bg: "#EBF3FA",
          border: "#C3D9EE",
          text: "#1E4268",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["JetBrains Mono", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
