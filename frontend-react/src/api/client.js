/**
 * Axios client pre-configured for the NetflixGPT Flask backend.
 *
 * - baseURL is the same origin in production; in dev, Vite proxies
 *   /chat / /auth / etc. to http://localhost:5000.
 * - With-credentials so the HttpOnly auth cookies are sent.
 */
import axios from 'axios';

const API = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '',
  withCredentials: true,
  timeout: 30_000,
  headers: { 'Content-Type': 'application/json' },
});

// Attach Bearer token from localStorage if present (for cookie-less clients).
API.interceptors.request.use((cfg) => {
  const tok = localStorage.getItem('nflx_access');
  if (tok) cfg.headers.Authorization = `Bearer ${tok}`;
  return cfg;
});

// Surface backend errors with helpful messages.
API.interceptors.response.use(
  (r) => r,
  (err) => {
    const data = err.response?.data || {};
    const msg = data.error || data.detail || err.message;
    err.userMessage = typeof msg === 'string' ? msg : JSON.stringify(msg);
    return Promise.reject(err);
  }
);

export default API;

/* ---------- Typed API helpers (JSDoc) ---------- */

/** @returns {Promise<{answer:string, sources:Array, num_retrieved:number}>} */
export const sendChat = (question, opts = {}) =>
  API.post('/chat', { question, top_k: opts.topK ?? 5, ...opts }).then((r) => r.data);

/** @returns {Promise<{event:string,data:any}>} via SSE stream */
export async function* streamChat(question, opts = {}) {
  const res = await fetch('/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ question, top_k: opts.topK ?? 5, ...opts }),
  });
  if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split('\n\n');
    buffer = events.pop();
    for (const ev of events) {
      const eventName = (ev.split('\n').find((l) => l.startsWith('event:')) || '').split(':')[1]?.trim();
      const dataLine = ev.split('\n').find((l) => l.startsWith('data:'));
      if (!dataLine) continue;
      let data;
      try { data = JSON.parse(dataLine.slice(5)); } catch { data = dataLine.slice(5); }
      yield { event: eventName, data };
    }
  }
}

/** Auth */
export const authRegister = (body) => API.post('/auth/register', body).then((r) => r.data);
export const authLogin    = (body) => API.post('/auth/login', body).then((r) => r.data);
export const authLogout   = ()     => API.post('/auth/logout', {}).then((r) => r.data);
export const authMe       = ()     => API.get('/auth/me').then((r) => r.data);
export const authRefresh  = (rt)   => API.post('/auth/refresh', { refresh_token: rt }).then((r) => r.data);
export const authGoogle   = (id_token) => API.post('/auth/google', { id_token }).then((r) => r.data);
export const otpStart     = (email, purpose = 'login') =>
  API.post('/auth/otp/start', { email, purpose }).then((r) => r.data);
export const otpVerify    = (email, code, purpose = 'login') =>
  API.post('/auth/otp/verify', { email, code, purpose }).then((r) => r.data);

/** Catalogue */
export const getStats           = () => API.get('/stats').then((r) => r.data);
export const getRecommendations = (topic) =>
  API.get('/recommendations', { params: topic ? { topic } : {} }).then((r) => r.data);
export const getHybridRecs      = (topic) =>
  API.get('/recommendations/hybrid', { params: topic ? { topic } : {} }).then((r) => r.data);
export const getMovieDetails    = (showId) => API.get(`/movie/${showId}`).then((r) => r.data);
export const getReviews         = (showId) => API.get(`/reviews/${showId}`).then((r) => r.data);
export const getPoster          = (showId) => API.get(`/poster/${showId}`).then((r) => r.data);

/** User data */
export const getHistory       = (sessionId) =>
  API.get('/history', { params: { session_id: sessionId } }).then((r) => r.data);
export const getSavedRecs     = (sessionId) =>
  API.get('/saved', { params: { session_id: sessionId } }).then((r) => r.data);
export const saveTitle        = (sessionId, item) =>
  API.post('/save', { session_id: sessionId, item }).then((r) => r.data);
export const unsaveTitle      = (sessionId, showId) =>
  API.delete(`/saved/${showId}`, { params: { session_id: sessionId } }).then((r) => r.data);

export const getWatchlist     = () => API.get('/watchlist').then((r) => r.data);
export const addWatchlist     = (item) => API.post('/watchlist', { item }).then((r) => r.data);
export const removeWatchlist  = (showId) => API.delete(`/watchlist/${showId}`).then((r) => r.data);
export const getFavorites     = () => API.get('/favorites').then((r) => r.data);
export const addFavorite      = (item) => API.post('/favorites', { item }).then((r) => r.data);
export const removeFavorite   = (showId) => API.delete(`/favorites/${showId}`).then((r) => r.data);

/* ---------- Chat history (Phase 1) ---------- */
export const listChats    = (params = {}) =>
  API.get('/api/chats', { params }).then((r) => r.data);
export const getChat     = (id) =>
  API.get(`/api/chats/${id}`).then((r) => r.data);
export const createChat  = (body) =>
  API.post('/api/chats', body).then((r) => r.data);
export const updateChat  = (id, body) =>
  API.put(`/api/chats/${id}`, body).then((r) => r.data);
export const deleteChat  = (id) =>
  API.delete(`/api/chats/${id}`).then((r) => r.data);
export const appendChatMessage = (id, body) =>
  API.post(`/api/chats/${id}/messages`, body).then((r) => r.data);
export const sendChatFeedback = (messageId, feedback) =>
  API.post(`/api/chats/messages/${messageId}/feedback`, { feedback }).then((r) => r.data);
