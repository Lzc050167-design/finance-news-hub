/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{vue,js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'Noto Sans SC', 'system-ui', 'sans-serif'],
        display: ['Inter', 'Noto Sans SC', 'system-ui', 'sans-serif'],
      },
      colors: {
        // Warm terracotta / rust — replaces the old green primary
        primary: {
          50: '#fdf4f0',
          100: '#fbe8df',
          200: '#f5cbb8',
          300: '#eda88a',
          400: '#e47e56',
          500: '#d4612e',
          600: '#c2410c',
          700: '#9a3412',
          800: '#7c2d12',
          900: '#431407',
        },
        // Warm dark surface tones — replaces cool zinc/surface
        surface: {
          50: '#faf8f5',
          100: '#f0ebe4',
          200: '#ddd5c9',
          700: '#2c2420',
          800: '#1e1915',
          900: '#141010',
          950: '#0c0a09',
        },
      },
    },
  },
  plugins: [],
}
