import { create } from 'zustand';
import { api, setAccessToken, setUnauthorizedHandler } from '../services/api';
import { queryClient } from '../services/queryClient';
import type { AuthResponse, UserProfile } from '../types';

interface AuthState {
  user: UserProfile | null;
  isInitialized: boolean;
  isLoading: boolean;
  initSession: () => Promise<void>;
  setAuth: (data: AuthResponse) => void;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => {
  setUnauthorizedHandler(() => {
    setAccessToken(null);
    queryClient.clear();
    set({ user: null });
  });

  return {
    user: null,
    isInitialized: false,
    isLoading: false,

    initSession: async () => {
      set({ isLoading: true });
      try {
        const res = await api.post<AuthResponse>('/api/auth/refresh', {});
        setAccessToken(res.data.access_token);
        set({ user: res.data.user, isInitialized: true, isLoading: false });
      } catch {
        setAccessToken(null);
        set({ user: null, isInitialized: true, isLoading: false });
      }
    },

    setAuth: (data: AuthResponse) => {
      queryClient.clear();
      setAccessToken(data.access_token);
      set({ user: data.user, isInitialized: true });
    },

    logout: async () => {
      try {
        await api.post('/api/auth/logout');
      } catch {
        // Ignore logout network error and clear local session
      }
      setAccessToken(null);
      queryClient.clear();
      set({ user: null });
    },

    refreshProfile: async () => {
      const res = await api.get<UserProfile>('/api/auth/me');
      set({ user: res.data });
    },
  };
});
