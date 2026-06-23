/** Soft UI tokens mirrored from the web (plan §10, §11). Dual shadows in RN are
 * implemented with two stacked shadow layers via react-native-shadow-2. */
export const theme = {
  colors: {
    base: "#E0E5EC",
    foreground: "#3D4852",
    muted: "#6B7280",
    accent: "#6C63FF",
    accentLight: "#8B84FF",
    accentSecondary: "#38B2AC",
    placeholder: "#A0AEC0",
  },
  radius: {
    card: 32,
    button: 16,
    inner: 12,
  },
  // Dual-shadow descriptors for react-native-shadow-2 (light TL + dark BR).
  shadow: {
    neu: {
      distance: 9,
      lightColor: "rgba(255,255,255,0.6)",
      darkColor: "rgba(163,177,198,0.6)",
    },
    inset: {
      distance: 6,
      lightColor: "rgba(255,255,255,0.5)",
      darkColor: "rgba(163,177,198,0.6)",
      inset: true,
    },
  },
  font: {
    display: "PlusJakartaSans",
    body: "DMSans",
  },
} as const;
