import { motion } from 'framer-motion';

export default function TypingIndicator() {
  return (
    <div className="flex items-center gap-3 px-4 py-3">
      <div className="w-9 h-9 rounded-lg bg-nflx-panel grid place-items-center text-lg">🎬</div>
      <div className="glass-card px-4 py-3 flex items-center gap-2">
        <div className="flex gap-1">
          {[0, 1, 2].map((i) => (
            <motion.span
              key={i}
              animate={{ y: [0, -4, 0], opacity: [0.4, 1, 0.4] }}
              transition={{ repeat: Infinity, duration: 1.2, delay: i * 0.15 }}
              className="w-2 h-2 rounded-full bg-nflx-accent2"
            />
          ))}
        </div>
        <span className="text-xs text-nflx-muted">NetflixGPT is typing…</span>
      </div>
    </div>
  );
}
