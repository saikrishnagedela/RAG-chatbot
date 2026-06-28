import { useState } from 'react';
import { motion } from 'framer-motion';
import { Volume2, Bell, Globe, Moon, Save } from 'lucide-react';
import toast from 'react-hot-toast';

export default function Settings() {
  const [tts, setTts] = useState(false);
  const [emailNotif, setEmailNotif] = useState(true);
  const [language, setLanguage] = useState('en');
  const [theme, setTheme] = useState('dark');

  function save() {
    toast.success('Settings saved');
  }

  return (
    <div className="h-full overflow-y-auto px-6 py-6 max-w-3xl mx-auto w-full">
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-3xl font-extrabold">Settings</h1>
        <p className="text-nflx-muted">Personalize your NetflixGPT experience.</p>
      </motion.div>

      <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                  className="glass-card p-6 mt-6 space-y-6">
        <Section icon={Volume2} title="Voice">
          <Toggle label="Read answers aloud (TTS)" value={tts} onChange={setTts} />
        </Section>

        <Section icon={Bell} title="Notifications">
          <Toggle label="Email me new recommendations weekly" value={emailNotif} onChange={setEmailNotif} />
        </Section>

        <Section icon={Globe} title="Language">
          <Select value={language} onChange={setLanguage}
                  options={[['en','English'], ['es','Español'], ['fr','Français'], ['ja','日本語'], ['ko','한국어']]} />
        </Section>

        <Section icon={Moon} title="Theme">
          <Select value={theme} onChange={setTheme}
                  options={[['dark','Dark (Netflix)'], ['midnight','Midnight'], ['black','OLED black']]} />
        </Section>

        <button onClick={save} className="btn-primary flex items-center gap-2">
          <Save size={16} /> Save changes
        </button>
      </motion.div>
    </div>
  );
}

function Section({ icon: Icon, title, children }) {
  return (
    <div>
      <div className="flex items-center gap-2 mb-3">
        <Icon size={16} className="text-nflx-accent2" />
        <h3 className="text-sm font-semibold">{title}</h3>
      </div>
      <div className="space-y-3">{children}</div>
    </div>
  );
}

function Toggle({ label, value, onChange }) {
  return (
    <label className="flex items-center justify-between gap-3 cursor-pointer">
      <span className="text-sm">{label}</span>
      <button type="button" role="switch" aria-checked={value}
              onClick={() => onChange(!value)}
              className={`relative w-10 h-6 rounded-full transition ${
                value ? 'bg-nflx-accent' : 'bg-nflx-panel2'}`}>
        <span className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white transition
                         ${value ? 'translate-x-4' : ''}`} />
      </button>
    </label>
  );
}

function Select({ value, onChange, options }) {
  return (
    <select value={value} onChange={(e) => onChange(e.target.value)}
            className="input-field">
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  );
}
