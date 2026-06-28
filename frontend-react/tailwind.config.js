/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        nflx: {
          bg:      '#0b0b13',
          bg2:     '#11111c',
          panel:   '#16161f',
          panel2:  '#1c1c26',
          border:  'rgba(255,255,255,0.08)',
          accent:  '#e50914',
          accent2: '#ff3d47',
          text:    '#e9e9ee',
          muted:   '#8a8aa0',
          gold:    '#f5c518',
          green:   '#22c55e',
        },
      },
      fontFamily: {
        sans:  ['Inter', 'Segoe UI', 'system-ui', 'sans-serif'],
        mono:  ['ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      animation: {
        'fade-in':  'fadeIn 0.3s ease-out',
        'slide-up': 'slideUp 0.4s cubic-bezier(0.34, 1.56, 0.64, 1)',
        'shimmer':  'shimmer 1.4s infinite linear',
        'pulse-dot':'pulseDot 2s infinite',
      },
      keyframes: {
        fadeIn:    { '0%': { opacity: 0 }, '100%': { opacity: 1 } },
        slideUp:   { '0%': { opacity: 0, transform: 'translateY(20px)' },
                     '100%': { opacity: 1, transform: 'translateY(0)' } },
        shimmer:   { '0%': { backgroundPosition: '200% 0' },
                     '100%': { backgroundPosition: '-200% 0' } },
        pulseDot:  { '0%, 100%': { opacity: 1 }, '50%': { opacity: 0.5 } },
      },
      backdropBlur: { xs: '2px' },
    },
  },
  plugins: [],
};
