import { Link, useLocation, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  MessageSquare, LayoutDashboard, Bookmark, User, Settings,
  LogOut, Sparkles,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const navItems = [
  { to: '/chat',      label: 'Chat',       Icon: MessageSquare },
  { to: '/dashboard', label: 'Dashboard',  Icon: LayoutDashboard },
  { to: '/watchlist', label: 'Watchlist',  Icon: Bookmark },
  { to: '/profile',   label: 'Profile',    Icon: User },
  { to: '/settings',  label: 'Settings',   Icon: Settings },
];

export default function Sidebar() {
  const { pathname } = useLocation();
  const nav = useNavigate();
  const { user, logout } = useAuth();

  return (
    <motion.aside
      initial={{ x: -40, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ duration: 0.4 }}
      className="w-64 shrink-0 border-r border-white/5 bg-nflx-bg2
                 flex flex-col gap-4 p-4"
    >
      {/* Brand */}
      <div className="flex items-center gap-3 px-2 py-2">
        <div className="w-10 h-10 grid place-items-center rounded-xl bg-nflx-accent
                        text-white font-black shadow-lg shadow-nflx-accent/40">
          N
        </div>
        <div>
          <h1 className="font-extrabold text-lg leading-none">
            Netflix<span className="text-nflx-accent2">GPT</span>
          </h1>
          <p className="text-[11px] text-nflx-muted mt-0.5">AI Movie Intelligence</p>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex flex-col gap-1">
        {navItems.map(({ to, label, Icon }) => {
          const active = pathname.startsWith(to);
          return (
            <Link
              key={to}
              to={to}
              className={`group flex items-center gap-3 px-3 py-2.5 rounded-xl
                          transition border border-transparent
                          ${active
                            ? 'bg-nflx-accent/10 text-nflx-accent2 border-nflx-accent/20'
                            : 'text-nflx-text/80 hover:bg-nflx-panel hover:text-nflx-text'}`}
            >
              <Icon size={18} className={active ? 'text-nflx-accent2' : ''} />
              <span className="text-sm font-medium">{label}</span>
              {active && (
                <motion.div
                  layoutId="active-pill"
                  className="ml-auto w-1.5 h-1.5 rounded-full bg-nflx-accent"
                />
              )}
            </Link>
          );
        })}
      </nav>

      {/* User card */}
      <div className="mt-auto glass-card p-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-500 to-purple-600
                          grid place-items-center text-white font-bold">
            {(user?.display_name || user?.email || '?')[0]?.toUpperCase()}
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-sm font-semibold truncate">
              {user?.display_name || 'Guest'}
            </div>
            <div className="text-[11px] text-nflx-muted truncate">{user?.email}</div>
          </div>
          <button
            onClick={async () => { await logout(); nav('/login'); }}
            title="Sign out"
            className="w-9 h-9 grid place-items-center rounded-lg hover:bg-nflx-panel2
                       text-nflx-muted hover:text-nflx-accent2 transition"
          >
            <LogOut size={16} />
          </button>
        </div>
      </div>

      <p className="text-[10px] text-nflx-muted/60 text-center">
        <Sparkles size={10} className="inline -mt-0.5" /> Powered by RAG · v3.0.0
      </p>
    </motion.aside>
  );
}
