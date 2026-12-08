import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#050914",
          900: "#091124",
          850: "#0d1730",
          800: "#111f3f",
          700: "#1a2d57",
        },
      },
    },
  },
  plugins: [],
};

export default config;
