/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          teal: "#013230",
          tealDark: "#012321",
          tealCard: "#02413e",
          tealBorder: "#0d5753",
          cream: "#f3ebdd",
          creamMuted: "#d4cab8",
          orange: "#ff6a1f",
          orangeHover: "#ff7f3f",
        },
      },
    },
  },
  plugins: [],
};
