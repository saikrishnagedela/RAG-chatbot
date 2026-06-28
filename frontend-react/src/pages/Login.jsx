import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Mail, Lock, Eye, EyeOff, Sparkles, KeyRound } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '../context/AuthContext';

export default function Login() {
  const { login, startOtp, verifyOtp, loginWithGoogle, loading } = useAuth();
  const nav = useNavigate();
  const [mode, setMode] = useState('password');     // password | otp
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [remember, setRemember] = useState(true);
  const [otpStep, setOtpStep] = useState('email'); // email | code
  const [otpCode, setOtpCode] = useState('');
  const [otpSending, setOtpSending] = useState(false);

  async function handlePassword(e) {
    e.preventDefault();
    try { await login({ email, password, remember_me: remember }); toast.success('Welcome back!'); nav('/chat'); }
    catch (err) { toast.error(err.userMessage || 'Login failed'); }
  }

  async function handleStartOtp() {
    setOtpSending(true);
    try { await startOtp(email, 'login'); toast.success('Code sent to your email'); setOtpStep('code'); }
    catch (err) { toast.error(err.userMessage || 'Failed to send OTP'); }
    finally { setOtpSending(false); }
  }

  async function handleVerifyOtp(e) {
    e.preventDefault();
    try { await verifyOtp(email, otpCode, 'login'); toast.success('Welcome!'); nav('/chat'); }
    catch (err) { toast.error(err.userMessage || 'Invalid code'); }
  }

  async function handleGoogle() {
    // In production, this would launch the Google Identity Services popup.
    // For the demo, prompt for a Google ID token (or use the GIS button).
    const id_token = prompt('Paste your Google ID token here (or click Cancel for the password flow):');
    if (!id_token) return;
    try { await loginWithGoogle(id_token); toast.success('Signed in with Google'); nav('/chat'); }
    catch (err) { toast.error(err.userMessage || 'Google sign-in failed'); }
  }

  return (
    <div className="min-h-screen w-screen grid place-items-center bg-nflx-bg relative overflow-hidden">
      <BackgroundBlobs />
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}
                  className="glass-card w-[420px] max-w-[92vw] p-8 relative">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-12 h-12 grid place-items-center rounded-2xl bg-nflx-accent text-white font-black text-2xl shadow-lg shadow-nflx-accent/40">N</div>
          <div>
            <h1 className="text-xl font-bold">Welcome back</h1>
            <p className="text-sm text-nflx-muted">Sign in to NetflixGPT</p>
          </div>
        </div>

        {/* Tabs */}
        <div className="grid grid-cols-2 mb-5 bg-nflx-panel2 rounded-xl p-1">
          {['password', 'otp'].map((m) => (
            <button key={m} onClick={() => { setMode(m); setOtpStep('email'); }}
                    className={`text-sm py-2 rounded-lg transition ${
                      mode === m ? 'bg-nflx-accent text-white shadow' : 'text-nflx-muted hover:text-nflx-text'
                    }`}>
              {m === 'password' ? 'Password' : 'Email code'}
            </button>
          ))}
        </div>

        {mode === 'password' ? (
          <form onSubmit={handlePassword} className="space-y-4">
            <Field icon={Mail} type="email" value={email} onChange={setEmail}
                   placeholder="you@netflix.com" label="Email" required />
            <Field icon={Lock} type={showPwd ? 'text' : 'password'} value={password}
                   onChange={setPassword} placeholder="••••••••" label="Password" required
                   suffix={showPwd ? <EyeOff size={16} /> : <Eye size={16} />}
                   onSuffix={() => setShowPwd((v) => !v)} />
            <div className="flex items-center justify-between text-xs">
              <label className="flex items-center gap-2 cursor-pointer text-nflx-muted">
                <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)}
                       className="accent-nflx-accent" /> Remember me
              </label>
              <Link to="/register" className="text-nflx-accent2 hover:underline">Create account</Link>
            </div>
            <button type="submit" disabled={loading} className="btn-primary w-full">
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        ) : otpStep === 'email' ? (
          <form onSubmit={(e) => { e.preventDefault(); handleStartOtp(); }} className="space-y-4">
            <p className="text-xs text-nflx-muted">We'll email you a 6-digit sign-in code.</p>
            <Field icon={Mail} type="email" value={email} onChange={setEmail}
                   placeholder="you@netflix.com" label="Email" required />
            <button type="submit" disabled={otpSending || loading} className="btn-primary w-full">
              {otpSending ? 'Sending…' : <><KeyRound size={16} className="inline -mt-0.5 mr-2" />Send code</>}
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifyOtp} className="space-y-4">
            <p className="text-xs text-nflx-muted">Code sent to <strong>{email}</strong>.
              <button type="button" onClick={() => setOtpStep('email')}
                      className="ml-2 text-nflx-accent2 hover:underline">Change</button></p>
            <Field icon={KeyRound} type="text" value={otpCode} onChange={setOtpCode}
                   placeholder="123456" label="6-digit code" required maxLength={6} />
            <button type="submit" disabled={loading || otpCode.length !== 6} className="btn-primary w-full">
              {loading ? 'Verifying…' : 'Verify & sign in'}
            </button>
          </form>
        )}

        <div className="my-5 flex items-center gap-3 text-[11px] uppercase tracking-wider text-nflx-muted">
          <div className="flex-1 h-px bg-white/10" />
          OR
          <div className="flex-1 h-px bg-white/10" />
        </div>

        <button onClick={handleGoogle} className="btn-secondary w-full flex items-center justify-center gap-2">
          <svg width="18" height="18" viewBox="0 0 48 48"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3c-1.6 4.6-6 8-11.3 8-6.6 0-12-5.4-12-12s5.4-12 12-12c3 0 5.7 1.1 7.8 3l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.2-.1-2.3-.4-3.5z"/><path fill="#FF3D00" d="M6.3 14.7l6.6 4.8C14.7 15.1 19 12 24 12c3 0 5.7 1.1 7.8 3l5.7-5.7C34 6.1 29.3 4 24 4c-7.7 0-14.4 4.4-17.7 10.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.1 35.6 26.7 36 24 36c-5.3 0-9.7-3.4-11.3-8L6.2 32.9C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.3-2.3 4.3-4.2 5.7l6.2 5.2c-.4.4 6.7-4.9 6.7-14.9 0-1.2-.1-2.3-.4-3.5z"/></svg>
          Continue with Google
        </button>

        <p className="mt-6 text-center text-xs text-nflx-muted">
          New here? <Link to="/register" className="text-nflx-accent2 hover:underline">Create an account</Link>
        </p>
        <p className="mt-3 text-center text-[10px] text-nflx-muted/60 flex items-center justify-center gap-1">
          <Sparkles size={10} /> Secured by JWT + bcrypt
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

function BackgroundBlobs() {
  return (
    <>
      <div className="absolute -top-40 -left-40 w-[600px] h-[600px] bg-nflx-accent/20 rounded-full blur-3xl animate-pulse" />
      <div className="absolute -bottom-40 -right-40 w-[600px] h-[600px] bg-blue-500/10 rounded-full blur-3xl" />
    </>
  );
}
