import type { Config } from "tailwindcss";

/** Neumorphism + Sri Lankan government palette (maroon · gold · green). */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        base: "#F4EFE6",
        foreground: "#2C2419",
        muted: "#5C5348",
        accent: "#8B1538",
        "accent-light": "#A91D45",
        "accent-secondary": "#1B7340",
        "accent-gold": "#C9A227",
        "accent-saffron": "#E8A317",
        placeholder: "#9A9085",
      },
      fontFamily: {
        display: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        body: ['"DM Sans"', "system-ui", "sans-serif"],
      },
      borderRadius: {
        "2xl": "16px",
        "3xl": "24px",
        neu: "32px",
      },
      boxShadow: {
        neu: "9px 9px 16px rgba(180,160,130,0.45), -9px -9px 16px rgba(255,255,255,0.7)",
        "neu-hover":
          "12px 12px 20px rgba(180,160,130,0.5), -12px -12px 20px rgba(255,255,255,0.75)",
        "neu-sm": "5px 5px 10px rgba(180,160,130,0.4), -5px -5px 10px rgba(255,255,255,0.65)",
        "neu-inset":
          "inset 6px 6px 10px rgba(180,160,130,0.45), inset -6px -6px 10px rgba(255,255,255,0.65)",
        "neu-inset-deep":
          "inset 10px 10px 20px rgba(180,160,130,0.5), inset -10px -10px 20px rgba(255,255,255,0.7)",
        "neu-inset-sm":
          "inset 3px 3px 6px rgba(180,160,130,0.4), inset -3px -3px 6px rgba(255,255,255,0.6)",
      },
      keyframes: {
        float: {
          "0%, 100%": { transform: "translateY(0)" },
          "50%": { transform: "translateY(-10px)" },
        },
        "fade-in": {
          from: { opacity: "0" },
          to: { opacity: "1" },
        },
        "fade-in-up": {
          from: { opacity: "0", transform: "translateY(8px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        "slide-in-left": {
          from: { opacity: "0", transform: "translateX(-12px)" },
          to: { opacity: "1", transform: "translateX(0)" },
        },
        "pulse-ring": {
          "0%": { transform: "scale(0.95)", opacity: "0.7" },
          "70%": { transform: "scale(1.1)", opacity: "0" },
          "100%": { transform: "scale(0.95)", opacity: "0" },
        },
      },
      animation: {
        float: "float 3s ease-in-out infinite",
        "fade-in": "fade-in 0.3s ease-out",
        "fade-in-up": "fade-in-up 0.35s ease-out",
        "slide-in-left": "slide-in-left 0.3s ease-out",
        "pulse-ring": "pulse-ring 1.5s cubic-bezier(0.4,0,0.6,1) infinite",
      },
    },
  },
  plugins: [],
} satisfies Config;
