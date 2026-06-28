import { create } from 'zustand';
import { persist, createJSONStorage } from 'zustand/middleware';
import * as api from '../api/client';

/**
 * Chat history store (Phase 1).
 *
 * Responsibilities:
 *   - Load / list / create / rename / pin / delete chat sessions.
 *   - Persist the active chat id to localStorage so the previous
 *     conversation is automatically restored on page refresh.
 *   - Group sessions into Today / Yesterday / Previous 7 days / Older
 *     so the sidebar can render ChatGPT-style sections.
 *   - Support search + infinite scroll.
 *
 * The store survives a browser refresh because `activeChatId` and
 * `pinnedIds` are persisted via the zustand `persist` middleware.
 */
export const useChatStore = create(
  persist(
    (set, get) => ({
      // ---------- STATE ----------
      chats:        [],          // list of chat sessions (server-paginated)
      groups:       {},          // Pinned / Today / Yesterday / Previous 7 days / Older
      activeChatId: null,        // currently selected chat (persisted)
      loading:      false,
      error:        null,
      query:        "",           // search query (persisted? no — session-only)
      hasMore:      true,
      offset:       0,
      limit:        50,

      // ---------- HELPERS ----------
      _byId: () => {
        const map = {};
        for (const c of get().chats) map[c.id] = c;
        return map;
      },

      _group: (sessions) => {
        const groups = {
          Pinned: [], Today: [], Yesterday: [],
          "Previous 7 days": [], Older: [],
        };
        const now = new Date();
        const startOfDay = new Date(now); startOfDay.setHours(0, 0, 0, 0);
        const startOfYesterday = new Date(startOfDay); startOfYesterday.setDate(startOfDay.getDate() - 1);
        const startOfWeek = new Date(startOfDay); startOfWeek.setDate(startOfDay.getDate() - 7);

        for (const s of sessions) {
          if (s.pinned) { groups.Pinned.push(s); continue; }
          const ts = s.updated_at ? new Date(s.updated_at) : null;
          if (!ts)                { groups.Older.push(s); }
          else if (ts >= startOfDay)        groups.Today.push(s);
          else if (ts >= startOfYesterday)  groups.Yesterday.push(s);
          else if (ts >= startOfWeek)       groups["Previous 7 days"].push(s);
          else                              groups.Older.push(s);
        }
        return groups;
      },

      // ---------- ACTIONS ----------
      setQuery: (q) => set({ query: q }),

      setActiveChat: (id) => set({ activeChatId: id }),

      /** Initial load — populates the sidebar. */
      loadChats: async ({ reset = true } = {}) => {
        if (reset) set({ loading: true, error: null, chats: [], offset: 0, hasMore: true });
        try {
          const { query } = get();
          const data = await api.listChats({
            limit: 50, offset: 0,
            q: query || undefined,
            group: 1,
          });
          const groups = data.groups || get()._group(data.sessions);
          set({
            chats: data.sessions,
            groups,
            offset: data.sessions.length,
            hasMore: data.sessions.length < (data.total || data.sessions.length),
            loading: false,
          });
        } catch (e) {
          set({ error: e.userMessage || e.message, loading: false });
        }
      },

      /** Infinite-scroll loader — called when the sidebar reaches the bottom. */
      loadMore: async () => {
        const { loading, hasMore, offset, query } = get();
        if (loading || !hasMore) return;
        set({ loading: true });
        try {
          const data = await api.listChats({
            limit: 50, offset,
            q: query || undefined,
            group: 0,                      // don't return groups for page 2+
          });
          const merged = [...get().chats, ...data.sessions];
          set({
            chats: merged,
            groups: get()._group(merged),
            offset: merged.length,
            hasMore: merged.length < (data.total || merged.length),
            loading: false,
          });
        } catch (e) {
          set({ error: e.userMessage || e.message, loading: false });
        }
      },

      /** Create a brand-new chat and switch to it. */
      newChat: async (initialTitle = "New chat") => {
        try {
          const data = await api.createChat({ title: initialTitle });
          // Prepend so it's at the top of the list.
          const merged = [data.session, ...get().chats];
          set({
            chats: merged,
            groups: get()._group(merged),
            activeChatId: data.session.id,
          });
          return data.session;
        } catch (e) {
          set({ error: e.userMessage || e.message });
          throw e;
        }
      },

      /** Rename a chat (in-place). */
      renameChat: async (id, title) => {
        try {
          const data = await api.updateChat(id, { title });
          const merged = get().chats.map((c) =>
            c.id === id ? { ...c, ...data.session } : c
          );
          set({ chats: merged, groups: get()._group(merged) });
        } catch (e) {
          set({ error: e.userMessage || e.message });
          throw e;
        }
      },

      /** Pin / unpin. */
      togglePin: async (id) => {
        const current = get().chats.find((c) => c.id === id);
        if (!current) return;
        try {
          const data = await api.updateChat(id, { pinned: !current.pinned });
          const merged = get().chats.map((c) =>
            c.id === id ? { ...c, ...data.session } : c
          );
          set({ chats: merged, groups: get()._group(merged) });
        } catch (e) {
          set({ error: e.userMessage || e.message });
        }
      },

      /** Delete a chat. If it was the active one, switch to another. */
      removeChat: async (id) => {
        try {
          await api.deleteChat(id);
          const merged = get().chats.filter((c) => c.id !== id);
          const nextActive = get().activeChatId === id
            ? (merged[0]?.id ?? null)
            : get().activeChatId;
          set({
            chats: merged,
            groups: get()._group(merged),
            activeChatId: nextActive,
          });
        } catch (e) {
          set({ error: e.userMessage || e.message });
          throw e;
        }
      },

      /** Load a single chat's full messages. */
      fetchChat: async (id) => {
        try {
          const data = await api.getChat(id);
          return data;
        } catch (e) {
          set({ error: e.userMessage || e.message });
          throw e;
        }
      },

      /** Append a message to the active chat (and refetch its messages). */
      saveMessage: async (chatId, msg) => {
        try {
          await api.appendChatMessage(chatId, msg);
        } catch (e) {
          // Don't surface this to the user — the chat still works
          // even if the persistent save fails.
          console.warn("saveMessage failed:", e);
        }
      },

      /** After a brand-new message, refresh the sidebar ordering. */
      bumpChat: (id) => {
        const merged = [...get().chats];
        const idx = merged.findIndex((c) => c.id === id);
        if (idx === -1) return;
        const [c] = merged.splice(idx, 1);
        c.updated_at = new Date().toISOString();
        c.message_count = (c.message_count || 0) + 1;
        merged.unshift(c);
        set({ chats: merged, groups: get()._group(merged) });
      },

      clearError: () => set({ error: null }),
    }),
    {
      name: "nflx-chat",
      storage: createJSONStorage(() => localStorage),
      // Only persist the active chat id + cached chat titles so refresh
      // restores the open conversation.
      partialize: (s) => ({
        activeChatId: s.activeChatId,
        chats: s.chats.map((c) => ({
          id: c.id, title: c.title, pinned: c.pinned,
          message_count: c.message_count, preview: c.preview,
          updated_at: c.updated_at,
        })),
      }),
    }
  )
);
