/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        // TOMATO LIVE Forest Green & Warm Ivory Food-Commerce Design System
        forest: {
          DEFAULT: '#075B43',
          deep: '#064332',
          dark: '#032F26',
          soft: '#EBF5F1',
          border: '#CBE2D9',
        },
        sunshine: {
          DEFAULT: '#FFD84D',
          soft: '#FFF7D6',
          deep: '#F0BE1E',
        },
        tomato: {
          DEFAULT: '#F4512A',
          deep: '#DC3F1B',
          orange: '#F4512A',
          coral: '#FF7655',
          soft: 'rgba(244, 81, 42, 0.11)',
        },
        ivory: '#FFFDF8',
        cream: '#F7F5EE',
        // Semantic aliases used across dashboards for seamless consistency
        canvas: '#FFFDF8',
        midnight: '#032F26',
        surface: '#F7F5EE',
        card: '#FFFFFF',
        elevated: '#F2EFE6',
        peach: {
          light: '#FFF3E8',
          DEFAULT: '#FFE4CE',
          deep: '#FFD0AD',
        },
        ink: {
          DEFAULT: '#19231F',
          muted: '#66706A',
          subtle: '#8A938D',
        },
        mint: '#0E8A63',
        amberwarn: '#D9941A',
        crimson: '#D63D3D',
        line: '#EAECE6',
        obsidian: {
          bg: '#FFFDF8',
          surface: '#F7F5EE',
          secondary: '#FFFFFF',
          border: '#EAECE6',
        },
      },
      fontFamily: {
        sans: ['Inter', 'Manrope', 'system-ui', 'sans-serif'],
        display: ['"Plus Jakarta Sans"', 'Manrope', 'Inter', 'sans-serif'],
      },
      borderRadius: {
        '2xl': '16px',
        '3xl': '22px',
        '4xl': '28px',
      },
      boxShadow: {
        glow: '0 12px 28px -10px rgba(244, 81, 42, 0.42)',
        glowGreen: '0 14px 32px -12px rgba(7, 91, 67, 0.45)',
        glowOrange: '0 12px 30px -10px rgba(244, 81, 42, 0.35)',
        card: '0 6px 22px -12px rgba(25, 35, 31, 0.10), 0 1px 3px rgba(25, 35, 31, 0.04)',
        floating: '0 22px 48px -18px rgba(3, 47, 38, 0.22), 0 4px 14px rgba(3, 47, 38, 0.06)',
      },
      keyframes: {
        floatSlow: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-7px)' },
        },
        floatAlt: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(6px)' },
        },
        trailMove: {
          '0%': { strokeDashoffset: '120' },
          '100%': { strokeDashoffset: '0' },
        },
      },
      animation: {
        floatSlow: 'floatSlow 5.5s ease-in-out infinite',
        floatAlt: 'floatAlt 6.5s ease-in-out infinite',
        trailMove: 'trailMove 2.8s linear infinite',
      },
    },
  },
  plugins: [],
};
