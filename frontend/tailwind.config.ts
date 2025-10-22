import type { Config } from "tailwindcss"

const config: Config = {
  darkMode: ["class"],
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      container: { center: true, padding: "2rem", screens: { "2xl": "1400px" } },
    },
  },
  plugins: [require("tailwindcss-animate")],
}
export default config

