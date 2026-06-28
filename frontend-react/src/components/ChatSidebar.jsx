import { useState } from 'react';
import { motion } from 'framer-motion';
import { Plus, PanelLeftClose, PanelLeftOpen, Sparkles, LogOut, User } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useChatStore } from '../store/chatStore';
import { useAuth } from '../context/AuthContext';
import ChatHistory from './ChatHistory';

/**
 * ChatGPT-style left sidebar with conversation history.
 *
 * Features:
 *   - "New chat" button
 *   - Search + grouped history (Today / Yesterday / …)
 *   - Pin / rename / delete per chat
 *   - Infinite-scroll loader at the bottom
 *   - Collapse toggle (icon-only mode)
 *   - Active chat is highlighted
 *
 * Restoring active chat on refresh: handled in `Chat.jsx` via the chatStore.
 */
export default function ChatSidebar({ onSelectChat }) {
  const { user, logout } = useAuth();
  const { newChat, activeChatId } = useChatStore();
  const [collapsed, setCollapsed] = useState(false);

  async function handleNew() {
    try { await newChat("New chat"); }
    catch (e) { /* toast handled in store */ }
  }

  async function handleLogout() {
    await logout();
  }

  if (collapsed) {
    return (
      <aside className="w-14 shrink-0 border-r border-white/5 bg-nflx-bg2 flex flex-col items-center py-3 gap-3">
        <Brand collapsed />
        <button onClick={() => setCollapsed(false)}
                className="w-9 h-9 grid place-items-center rounded-lg hover:bg-nflx-panel text-nflx-muted hover:text-nflx-text"
                title="Expand sidebar">
          <PanelLeftOpen size={16} />
        </button>
        <button onClick={handleNew}
                className="w-9 h-9 grid place-items-center rounded-lg bg-nflx-accent text-white shadow shadow-nflx-accent/40"
                title="New chat">
          <Plus size={18} />
        </button>
        <ChatHistory collapsed />
      </aside>
    );
  }

  return (
    <motion.aside
      initial={{ x: -20, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ duration: 0.25 }}
      className="w-72 shrink-0 border-r border-white/5 bg-nflx-bg2 flex flex-col"
    >
      {/* Header */}
      <div className="px-3 py-3 flex items-center justify-between border-b border-white/5">
        <Brand />
        <div className="flex items-center gap-1">
          <Link to="/dashboard"
                className="w-8 h-8 grid place-items-center rounded-lg hover:bg-nflx-panel text-nflx-muted hover:text-nflx-text transition"
                title="Dashboard">
            <Sparkles size={15} />
          </Link>
          <button onClick={() => setCollapsed(true)}
                  className="w-8 h-8 grid place-items-center rounded-lg hover:bg-nflx-panel text-nflx-muted hover:text-nflx-text transition"
                  title="Collapse sidebar">
            <PanelLeftClose size={15} />
          </button>
        </div>
      </div>

      {/* New chat button */}
      <div className="px-3 py-3">
        <button onClick={handleNew}
                className="w-full flex items-center justify-center gap-2 bg-nflx-panel hover:bg-nflx-panel2 border border-white/10 rounded-lg px-3 py-2.5 text-sm font-semibold transition">
          <Plus size={15} /> New chat
        </button>
      </div>

      {/* History */}
      <ChatHistory onSelect={onSelectChat} />

      {/* User footer */}
      <div className="border-t border-white/5 px-3 py-3 flex items-center gap-2">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-600 grid place-items-center text-white font-bold text-xs shrink-0">
          {(user?.display_name || user?.email || "?")[0].toUpperCase()}
        </div>
        <div className="flex-1 min-w-0">
          <div className="text-xs font-semibold truncate">{user?.display_name || "Guest"}</div>
          <div className="text-[10px] text-nflx-muted truncate">{user?.email}</div>
        </div>
        <button onClick={handleLogout} title="Sign out"
                className="w-8 h-8 grid place-items-center rounded-lg hover:bg-nflx-panel text-nflx-muted hover:text-nflx-accent2 transition">
          <LogOut size={14} />
        </button>
      </div>
    </motion.aside>
  );
}

function Brand({ collapsed }) {
  return (
    <div className={`flex items-center gap-2 ${collapsed ? "justify-center" : ""}`}>
      <div className="w-9 h-9 grid place-items-center rounded-xl bg-nflx-accent text-white font-black shadow shadow-nflx-accent/40">
        N
      </div>
      {!collapsed && (
        <div>
          <h1 className="text-sm font-extrabold leading-none">
            Netflix<span className="text-nflx-accent2">GPT</span>
          </h1>
          <p className="text-[10px] text-nflx-muted mt-0.5">AI · v4.0.0</p>
        </div>
      )}
    </div>
  );
}
