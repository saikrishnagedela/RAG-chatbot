import { useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { Search, X } from 'lucide-react';
import ChatList from './ChatList';
import { useChatStore } from '../store/chatStore';

/**
 * Renders the full sidebar contents:
 *   - search input
 *   - one ChatList per group (Pinned / Today / Yesterday / Previous 7 days / Older)
 *   - infinite-scroll sentinel at the bottom
 *
 * All state lives in the chatStore (Zustand) so persistence + refresh
 * restore works automatically.
 */
export default function ChatHistory({ onSelect, collapsed = false }) {
  const {
    chats, groups, query,
    setQuery, activeChatId,
    loadChats, loadMore,
    renameChat, togglePin, removeChat,
  } = useChatStore();

  // Initial load.
  useEffect(() => { loadChats(); }, [loadChats]);

  // Re-load when query changes (debounced via simple effect timing).
  useEffect(() => {
    const t = setTimeout(() => loadChats(), 250);
    return () => clearTimeout(t);
  }, [query, loadChats]);

  // Infinite-scroll sentinel: when visible, call loadMore().
  const sentinelRef = useRef(null);
  useEffect(() => {
    if (!sentinelRef.current) return;
    const obs = new IntersectionObserver((entries) => {
      if (entries[0]?.isIntersecting) loadMore();
    }, { rootMargin: "200px" });
    obs.observe(sentinelRef.current);
    return () => obs.disconnect();
  }, [loadMore]);

  if (collapsed) {
    // Slim mode: only icons + tiny dots — used when sidebar is collapsed.
    return (
      <div className="px-2 py-3 text-center text-xs text-nflx-muted">
        {chats.length}
      </div>
    );
  }

  const groupOrder = ["Pinned", "Today", "Yesterday", "Previous 7 days", "Older"];

  return (
    <div className="flex flex-col h-full overflow-hidden">
      {/* Search bar */}
      <div className="px-3 pt-3 pb-2">
        <div className="relative">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-nflx-muted" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search chats…"
            className="w-full bg-nflx-panel border border-white/8 rounded-lg pl-8 pr-7 py-2 text-sm outline-none focus:border-nflx-accent transition"
          />
          {query && (
            <button onClick={() => setQuery("")}
                    className="absolute right-2 top-1/2 -translate-y-1/2 text-nflx-muted hover:text-nflx-text">
              <X size={14} />
            </button>
          )}
        </div>
      </div>

      {/* Grouped list */}
      <div className="flex-1 overflow-y-auto px-1">
        {groupOrder.map((g) => {
          const items = groups[g] || [];
          if (!items.length) return null;
          return (
            <ChatList
              key={g}
              title={g}
              sessions={items}
              activeId={activeChatId}
              onSelect={(id) => onSelect?.(id)}
              onRename={renameChat}
              onTogglePin={togglePin}
              onDelete={removeChat}
              onLoadMore={loadMore}
              hasMore={g === "Older" && useChatStore.getState().hasMore}
            />
          );
        })}

        {/* Infinite-scroll sentinel */}
        <div ref={sentinelRef} className="h-6" />

        {/* Empty state */}
        {!chats.length && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                      className="text-center text-xs text-nflx-muted py-12 px-4">
            <MessageSquarePlaceholder />
            <p className="mt-3">No conversations yet.</p>
            <p className="mt-1 opacity-70">Start a new chat from the top.</p>
          </motion.div>
        )}
      </div>
    </div>
  );
}

function MessageSquarePlaceholder() {
  return (
    <svg width="40" height="40" viewBox="0 0 24 24" fill="none"
         stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"
         className="mx-auto opacity-30">
      <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" />
    </svg>
  );
}
