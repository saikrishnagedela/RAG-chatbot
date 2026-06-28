import { useAuth } from '../context/AuthContext';
import { motion } from 'framer-motion';
import { Mail, Calendar, Star, MessageSquare } from 'lucide-react';

export default function Profile() {
  const { user } = useAuth();
  if (!user) return null;

  const stats = [
    { icon: Star,           label: 'Saved titles',     value: '—' },
    { icon: MessageSquare,  label: 'Chat messages',    value: '—' },
    { icon: Calendar,       label: 'Member since',     value: new Date().toLocaleDateString() },
  ];

  return (
    <div className="h-full overflow-y-auto px-6 py-6">
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-3xl font-extrabold mb-1">Your profile</h1>
        <p className="text-nflx-muted">Manage your account and viewing preferences.</p>
      </motion.div>

      <div className="grid lg:grid-cols-3 gap-4 mt-6">
        {/* Avatar card */}
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                    className="glass-card p-6 lg:col-span-1 text-center">
          <div className="w-24 h-24 rounded-3xl mx-auto grid place-items-center text-white font-black text-4xl
                          bg-gradient-to-br from-indigo-500 to-purple-600 shadow-xl">
            {(user.display_name || user.email)[0].toUpperCase()}
          </div>
          <h2 className="text-xl font-bold mt-4">{user.display_name || 'Netflix Viewer'}</h2>
          <p className="text-sm text-nflx-muted flex items-center justify-center gap-1.5 mt-1">
            <Mail size={14} /> {user.email}
          </p>
          <span className="inline-block mt-3 px-3 py-1 bg-nflx-accent/15 text-nflx-accent2 text-xs rounded-full capitalize">
            {user.role}
          </span>
        </motion.div>

        {/* Stats */}
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.05 }}
                    className="lg:col-span-2 grid sm:grid-cols-3 gap-3">
          {stats.map((s) => (
            <div key={s.label} className="glass-card p-4">
              <s.icon size={18} className="text-nflx-accent2 mb-2" />
              <div className="text-xs text-nflx-muted uppercase tracking-wider">{s.label}</div>
              <div className="text-lg font-bold mt-1">{s.value}</div>
            </div>
          ))}
        </motion.div>
      </div>

      <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.1 }}
                  className="glass-card p-6 mt-4">
        <h3 className="text-sm font-semibold mb-4">Account details</h3>
        <div className="grid sm:grid-cols-2 gap-4 text-sm">
          <Field label="User ID" value={`#${user.id}`} />
          <Field label="Email verified" value={user.email_verified ? '✓ Yes' : 'Pending'} />
          <Field label="Auth provider" value="Email + JWT" />
          <Field label="Display name"  value={user.display_name || '—'} />
        </div>
      </motion.div>
    </div>
  );
}

function Field({ label, value }) {
  return (
    <div>
      <div className="text-xs text-nflx-muted uppercase tracking-wider">{label}</div>
      <div className="mt-1 text-nflx-text">{value}</div>
    </div>
  );
}
