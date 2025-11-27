import type { Config } from "tailwindcss";
import defaultTheme from "tailwindcss/defaultTheme";

const config: Config = {
  darkMode: "class",

  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
    "./ui/**/*.{ts,tsx}",
    "./pages/**/*.{ts,tsx}",
    "./src/**/*.{ts,tsx}",
    "./app/**/*.{ts,tsx,css}",

  ],

  theme: {
    extend: {
      /* -------------------------------
         FONTS
      -------------------------------- */
      fontFamily: {
        sans: ["var(--font-geist-sans)", ...defaultTheme.fontFamily.sans],
        mono: ["var(--font-geist-mono)", ...defaultTheme.fontFamily.mono],
      },

      /* -------------------------------
         FORGERANGE COLORS
      -------------------------------- */
      colors: {
        fr: {
          orange: "var(--fr-orange)",
          "orange-mid": "var(--fr-orange-mid)",
          blue: "var(--fr-blue)",
          "blue-mid": "var(--fr-blue-mid)",
          bg: "var(--fr-bg)",
          "bg-alt": "var(--fr-bg-alt)",
          card: "var(--fr-card)",
          border: "var(--fr-border)",
          text: "var(--fr-text)",
          "text-muted": "var(--fr-text-muted)",

          success: "var(--fr-success)",
          warning: "var(--fr-warning)",
          error: "var(--fr-error)",
        },
      },

      /* -------------------------------
         GRADIENTS
      -------------------------------- */
      backgroundImage: {
        "fr-gradient": "var(--fr-gradient)",
      },

      /* -------------------------------
         SHADOWS
      -------------------------------- */
      boxShadow: {
        "fr-soft": "0 18px 40px rgba(0,0,0,0.65)",
        "fr-glow":
          "0 0 16px rgba(255,122,31,0.45), 0 0 18px rgba(28,137,255,0.55)",
      },

      /* -------------------------------
         RADII
      -------------------------------- */
      borderRadius: {
        xl: "0.75rem",
        "2xl": "1rem",
      },

      /* -------------------------------
         ANIMATIONS
      -------------------------------- */
      animation: {
        "fr-pulse": "fr-pulse 2.4s ease-in-out infinite",
        "fr-glow": "fr-glow 3s ease-in-out infinite",
      },
      keyframes: {
        "fr-pulse": {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.6" },
        },
        "fr-glow": {
          "0%, 100%": { boxShadow: "0 0 0 rgba(0,0,0,0)" },
          "50%": {
            boxShadow: "0 0 24px rgba(41,163,255,0.55)",
          },
        },
      },

      /* -------------------------------
         HEXAGON CLIP PATH
      -------------------------------- */
      clipPath: {
        hex: "polygon(25% 0%, 75% 0%, 100% 50%, 75% 100%, 25% 100%, 0% 50%)",
      },
    },
  },

};

export default config;
