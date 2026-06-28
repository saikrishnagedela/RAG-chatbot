import { motion, AnimatePresence } from 'framer-motion';
import { Pin, MessageSquare, Trash2, MoreHorizontal } from 'lucide-react';
import { useState } from 'react';
import clsx from 'clsx';

/**
 * Renders a single labelled section of the sidebar — header + items.
 *
 * Props:
 *   title    — group label ("Today", "Yesterday", "Pinned" …)
 *   sessions — array of chat session objects
 *   activeId — currently-selected chat id
 *   onSelect (id)
 *   onRename (id, newTitle)
 *   onTogglePin (id)
 *   onDelete (id)
 *   onLoadMore ()  — fires when user scrolls to bottom (infinite scroll)
 *   hasMore        — show "loading more…" spinner
 */
export default function ChatList({
  title, sessions, activeId,
  onSelect, onRename, onTogglePin, onDelete,
  onLoadMore, hasMore,
}) {
  return (
    <section className="px-2 pb-2">
      {title && (
        <h3 className="px-2 pt-3 pb-1 text-[10px] font-bold uppercase tracking-wider text-nflx-muted">
          {title}
        </h3>
      )}
      <ul>
        <AnimatePresence initial={false}>
          {sessions.map((s) => (
            <ChatListItem
              key={s.id}
              session={s}
              active={s.id === activeId}
              onSelect={() => onSelect(s.id)}
              onRename={(t) => onRename(s.id, t)}
              onTogglePin={() => onTogglePin(s.id)}
              onDelete={() => onDelete(s.id)}
            />
          ))}
        </AnimatePresence>
      </ul>
      {title === "Older" && hasMore && (
        <li>
          <button onClick={onLoadMore}
                  className="w-full text-left px-3 py-2 text-xs text-nflx-muted hover:text-nflx-text transition">
            Load more…
          </button>
        </li>
      )}
    </section>
  );
}

/** One row in the sidebar. */
function ChatListItem({ session, active, onSelect, onRename, onTogglePin, onDelete }) {
  const [renaming, setRenaming] = useState(false);
  const [draft, setDraft]       = useState(session.title);
  const [menu, setMenu]         = useState(false);

  function commitRename() {
    const t = draft.trim();
    if (t && t !== session.title) onRename(t);
    setRenaming(false);
  }

  return (
    <motion.li
      layout
      initial={{ opacity: 0, x: -8 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -8 }}
      transition={{ duration: 0.15 }}
      onClick={() => !renaming && onSelect()}
      className={clsx(
        "group relative flex items-center gap-2 px-3 py-2 rounded-lg cursor-pointer text-sm transition border border-transparent",
        active
          ? "bg-nflx-accent/15 text-nflx-text border-nflx-accent/30"
          : "text-nflx-text/80 hover:bg-nflx-panel hover:text-nflx-text"
      )}
    >
      {session.pinned && <Pin size={11} className="text-nflx-accent2 shrink-0" />}

      {renaming ? (
        <input
          autoFocus
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onClick={(e) => e.stopPropagation()}
          onBlur={commitRename}
          onKeyDown={(e) => {
            if (e.key === "Enter") commitRename();
            else if (e.key === "Escape") { setDraft(session.title); setRenaming(false); }
          }}
          className="flex-1 bg-nflx-panel2 px-2 py-1 rounded text-sm outline-none border border-nflx-accent"
        />
      ) : (
        <span
          onDoubleClick={(e) => { e.stopPropagation(); setRenaming(true); }}
          className="flex-1 truncate"
          title={session.title}
        >
          {session.title || "Untitled chat"}
        </span>
      )}

      {!renaming && (
        <div className="opacity-0 group-hover:opacity-100 transition flex items-center gap-1">
          {session.message_count > 0 && (
            <span className="text-[10px] text-nflx-muted">{session.message_count}</span>
          )}
          <button
            onClick={(e) => { e.stopPropagation(); setMenu((v) => !v); }}
            className="w-6 h-6 grid place-items-center rounded hover:bg-nflx-panel2 text-nflx-muted hover:text-nflx-text"
            title="More"
          >
            <MoreHorizontal size={14} />
          </button>
        </div>
      )}

      {/* Floating menu */}
      {menu && (
        <div
          onClick={(e) => e.stopPropagation()}
          className="absolute right-2 top-9 z-20 glass-card p-1 min-w-[140px] text-xs"
        >
          <MenuItem onClick={() => { setMenu(false); setRenaming(true); }}>
            ✏️ Rename
          </MenuItem>
          <MenuItem onClick={() => { setMenu(false); onTogglePin(); }}>
            {session.pinned ? "📌 Unpin" : "📌 Pin"}
          </MenuItem>
          <MenuItem onClick={() => { setMenu(false); onDelete(); }} danger>
            🗑 Delete
          </MenuItem>
        </div>
      )}
    </motion.li>
  );
}

function MenuItem({ children, onClick, danger }) {
  return (
    <button
      onClick={onClick}
      className={clsx(
        "w-full text-left px-3 py-2 rounded transition",
        danger
          ? "text-red-400 hover:bg-red-500/15"
          : "text-nflx-text hover:bg-nflx-panel2"
      )}
    >
      {children}
    </button>
  );
}
