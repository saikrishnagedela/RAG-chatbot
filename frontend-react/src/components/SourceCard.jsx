import { motion } from 'framer-motion';
import { Star, Globe, Calendar, Film } from 'lucide-react';
import clsx from 'clsx';

export default function SourceCard({ src, onSave, onShare, isSaved, idx = 0 }) {
  const initial = (src.title || '?')[0]?.toUpperCase();
  const rating = src.rating || '—';
  const country = (src.country || '').split(',')[0].trim() || '—';
  const year = src.year || '—';
  const matchPct = Math.round((src.score || 0) * 100);

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: idx * 0.06 }}
      whileHover={{ y: -3 }}
      className="source-card group flex gap-3"
    >
      <div className="w-14 h-20 shrink-0 rounded-md bg-gradient-to-br from-nflx-accent to-[#7c1b22]
                          grid place-items-center text-white font-black text-2xl
                          transition group-hover:scale-105 group-hover:rotate-[-1deg]">
        {src.poster_url ? (
          <img src={src.poster_url} alt={src.title}
               className="w-full h-full object-cover rounded-md"
               loading="lazy" />
        ) : initial}
      </div>
      <div className="flex-1 min-w-0 flex flex-col gap-1">
        <h4 className="text-sm font-semibold truncate">{src.title}</h4>
        <div className="flex flex-wrap gap-1">
          {src.type && <span className="badge">{src.type}</span>}
          {year !== '—' && (
            <span className="badge flex items-center gap-1">
              <Calendar size={10} /> {year}
            </span>
          )}
          <span className="badge flex items-center gap-1 text-nflx-gold">
            <Star size={10} /> {rating}
          </span>
          {country !== '—' && (
            <span className="badge flex items-center gap-1 text-blue-300">
              <Globe size={10} /> {country}
            </span>
          )}
          {src.primary_genre && (
            <span className="badge flex items-center gap-1 text-nflx-accent2">
              <Film size={10} /> {src.primary_genre}
            </span>
          )}
          <span className="badge text-nflx-green">{matchPct}% match</span>
        </div>
        {src.description && (
          <p className="text-xs text-nflx-muted line-clamp-2">{src.description}</p>
        )}
        <div className="flex gap-2 mt-1">
          <button
            onClick={() => onSave?.(src)}
            className={clsx(
              "text-xs px-2.5 py-1 rounded-full font-semibold transition",
              isSaved ? "bg-nflx-green text-white" : "bg-nflx-accent/15 text-nflx-accent2 hover:bg-nflx-accent hover:text-white"
            )}
          >
            {isSaved ? '✓ Saved' : '＋ Save'}
          </button>
          {onShare && (
            <button
              onClick={() => onShare(src)}
              className="text-xs px-2.5 py-1 rounded-full bg-nflx-panel2 text-nflx-muted hover:text-nflx-text transition"
            >
              🔗 Share
            </button>
          )}
        </div>
      </div>
    </motion.div>
  );
}
