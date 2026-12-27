import { create } from 'zustand';

interface ThemeState {
  isDark: boolean;
  toggle: () => void;
  setDark: (dark: boolean) => void;
}

const initialDark =
  typeof window !== 'undefined' &&
  window.localStorage.getItem('tomato_theme') === 'dark';

if (typeof document !== 'undefined') {
  document.documentElement.classList.toggle('dark', initialDark);
}

export const useThemeStore = create<ThemeState>((set) => ({
  isDark: initialDark,
  toggle: () =>
    set((state) => {
      const next = !state.isDark;
      document.documentElement.classList.toggle('dark', next);
      window.localStorage.setItem('tomato_theme', next ? 'dark' : 'light');
      return { isDark: next };
    }),
  setDark: (dark) => {
    document.documentElement.classList.toggle('dark', dark);
    window.localStorage.setItem('tomato_theme', dark ? 'dark' : 'light');
    set({ isDark: dark });
  },
}));
