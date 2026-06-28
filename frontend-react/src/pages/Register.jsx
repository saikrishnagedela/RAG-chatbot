import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Mail, Lock, User as UserIcon, Eye, EyeOff, CheckCircle2 } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '../context/AuthContext';

export default function Register() {
  const { register, loading } = useAuth();
  const nav = useNavigate();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);

  const checks = [
    { label: '8+ characters',       ok: password.length >= 8 },
    { label: '1 uppercase letter',  ok: /[A-Z]/.test(password) },
    { label: '1 number',            ok: /\d/.test(password) },
  ];

  async function submit(e) {
    e.preventDefault();
    if (!checks.every((c) => c.ok)) return toast.error('Password too weak');
    try {
      await register({ email, password, display_name: name });
      toast.success('Welcome to NetflixGPT!');
      nav('/chat');
    } catch (err) { toast.error(err.userMessage || 'Registration failed'); }
  }

  return (
    <div className="min-h-screen w-screen grid place-items-center bg-nflx-bg relative overflow-hidden">
      <div className="absolute -top-40 -left-40 w-[600px] h-[600px] bg-nflx-accent/20 rounded-full blur-3xl animate-pulse" />
      <div className="absolute -bottom-40 -right-40 w-[600px] h-[600px] bg-purple-500/10 rounded-full blur-3xl" />

      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.5 }}
                  className="glass-card w-[440px] max-w-[92vw] p-8 relative">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-12 h-12 grid place-items-center rounded-2xl bg-nflx-accent text-white font-black text-2xl shadow-lg shadow-nflx-accent/40">N</div>
          <div>
            <h1 className="text-xl font-bold">Create your account</h1>
            <p className="text-sm text-nflx-muted">Start discovering with NetflixGPT</p>
          </div>
        </div>

        <form onSubmit={submit} className="space-y-4">
          <Field icon={UserIcon} label="Display name" type="text" value={name} onChange={setName}
                 placeholder="Cinema lover" required />
          <Field icon={Mail} label="Email" type="email" value={email} onChange={setEmail}
                 placeholder="you@netflix.com" required />
          <Field icon={Lock} label="Password" type={showPwd ? 'text' : 'password'}
                 value={password} onChange={setPassword} placeholder="Strong password"
                 required minLength={8}
                 suffix={showPwd ? <EyeOff size={16} /> : <Eye size={16} />}
                 onSuffix={() => setShowPwd((v) => !v)} />

          {/* Strength meter */}
          <div className="grid grid-cols-3 gap-2">
            {checks.map((c) => (
              <div key={c.label} className={`text-[10px] flex items-center gap-1
                                            ${c.ok ? 'text-nflx-green' : 'text-nflx-muted'}`}>
                <CheckCircle2 size={12} /> {c.label}
              </div>
            ))}
          </div>

          <button type="submit" disabled={loading} className="btn-primary w-full">
            {loading ? 'Creating…' : 'Create account'}
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-nflx-muted">
          Already have one? <Link to="/login" className="text-nflx-accent2 hover:underline">Sign in</Link>
        </p>
      </motion.div>
    </div>
  );
}

function Field({ icon: Icon, label, suffix, onSuffix, ...rest }) {
  return (
    <label className="block">
      <span className="text-xs text-nflx-muted">{label}</span>
      <div className="relative mt-1">
        <Icon size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-nflx-muted" />
        <input {...rest}
               onChange={(e) => rest.onChange?.(e.target.value)}
               className="input-field pl-10 pr-10" />
        {suffix && (
          <button type="button" onClick={onSuffix}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-nflx-muted hover:text-nflx-text">
            {suffix}
          </button>
        )}
      </div>
    </label>
  );
}
