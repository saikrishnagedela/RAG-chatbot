import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import * as api from '../api/client';

/**
 * Auth store (Zustand) — persists access/refresh tokens + user to localStorage.
 * Falls back gracefully when /auth/me is unavailable.
 */
export const useAuth = create(
  persist(
    (set, get) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      loading: false,
      error: null,

      async register(body) {
        set({ loading: true, error: null });
        try {
          const data = await api.authRegister(body);
          set({
            user: data.user, accessToken: data.access_token,
            refreshToken: data.refresh_token, loading: false,
          });
          localStorage.setItem('nflx_access',  data.access_token);
          localStorage.setItem('nflx_refresh', data.refresh_token);
          return data.user;
        } catch (e) {
          set({ error: e.userMessage || e.message, loading: false });
          throw e;
        }
      },
      async login(body) {
        set({ loading: true, error: null });
        try {
          const data = await api.authLogin(body);
          set({
            user: data.user, accessToken: data.access_token,
            refreshToken: data.refresh_token, loading: false,
          });
          localStorage.setItem('nflx_access',  data.access_token);
          localStorage.setItem('nflx_refresh', data.refresh_token);
          return data.user;
        } catch (e) {
          set({ error: e.userMessage || e.message, loading: false });
          throw e;
        }
      },
      async loginWithGoogle(idToken) {
        set({ loading: true, error: null });
        try {
          const data = await api.authGoogle(idToken);
          set({
            user: data.user, accessToken: data.access_token,
            refreshToken: data.refresh_token, loading: false,
          });
          localStorage.setItem('nflx_access',  data.access_token);
          localStorage.setItem('nflx_refresh', data.refresh_token);
          return data.user;
        } catch (e) {
          set({ error: e.userMessage || e.message, loading: false });
          throw e;
        }
      },
      async startOtp(email, purpose = 'login') {
        return api.otpStart(email, purpose);
      },
      async verifyOtp(email, code, purpose = 'login') {
        set({ loading: true, error: null });
        try {
          const data = await api.otpVerify(email, code, purpose);
          if (data.access_token) {
            set({
              user: data.user, accessToken: data.access_token,
              refreshToken: data.refresh_token, loading: false,
            });
            localStorage.setItem('nflx_access',  data.access_token);
            localStorage.setItem('nflx_refresh', data.refresh_token);
          }
          set({ loading: false });
          return data;
        } catch (e) {
          set({ error: e.userMessage || e.message, loading: false });
          throw e;
        }
      },
      async logout() {
        try { await api.authLogout(); } catch {}
        set({ user: null, accessToken: null, refreshToken: null });
        localStorage.removeItem('nflx_access');
        localStorage.removeItem('nflx_refresh');
      },
      async refreshSession() {
        const rt = get().refreshToken || localStorage.getItem('nflx_refresh');
        if (!rt) return;
        try {
          const data = await api.authRefresh(rt);
          set({ accessToken: data.access_token, refreshToken: data.refresh_token });
          localStorage.setItem('nflx_access',  data.access_token);
          localStorage.setItem('nflx_refresh', data.refresh_token);
        } catch {
          set({ user: null, accessToken: null, refreshToken: null });
        }
      },
      async loadMe() {
        try {
          const tok = get().accessToken || localStorage.getItem('nflx_access');
          if (!tok) return;
          const data = await api.authMe();
          set({ user: data.user });
        } catch {
          // token expired — try a silent refresh
          await get().refreshSession();
        }
      },
    }),
    {
      name: 'nflx-auth',
      partialize: (s) => ({ user: s.user, accessToken: s.accessToken, refreshToken: s.refreshToken }),
    }
  )
);
