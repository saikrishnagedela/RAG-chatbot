import { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Bookmark, Trash2, Search } from 'lucide-react';
import toast from 'react-hot-toast';
import { getWatchlist, removeWatchlist, getFavorites, addFavorite, removeFavorite } from '../api/client';
import SourceCard from '../components/SourceCard';

export default function Watchlist() {
  const [tab, setTab] = useState('watchlist');
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');

  useEffect(() => { load(); }, [tab]);

  async function load() {
    setLoading(true);
    try {
      const data = tab === 'watchlist' ? await getWatchlist() : await getFavorites();
      setItems(data[tab] || []);
    } catch (e) { toast.error(e.userMessage || 'Failed to load'); }
    finally { setLoading(false); }
  }

  async function remove(src) {
    try {
      if (tab === 'watchlist') await removeWatchlist(src.show_id);
      else await removeFavorite(src.show_id);
      setItems((arr) => arr.filter((x) => x.show_id !== src.show_id));
      toast.success('Removed');
    } catch (e) { toast.error(e.userMessage || 'Failed'); }
  }

  async function moveToFavorites(src) {
    try {
      await addFavorite({ show_id: src.show_id, title: src.title, year: src.year,
                         rating: src.rating, country: src.country, genre: src.genre,
                         description: src.description, score: src.score });
      await removeWatchlist(src.show_id);
      setItems((arr) => arr.filter((x) => x.show_id !== src.show_id));
      toast.success('Moved to favorites');
    } catch (e) { toast.error(e.userMessage || 'Failed'); }
  }

  const filtered = items.filter((i) =>
    !query || (i.title || '').toLowerCase().includes(query.toLowerCase()));

  return (
    <div className="h-full overflow-y-auto px-6 py-6">
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }}
                  className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-3xl font-extrabold">{tab === 'watchlist' ? 'Watchlist' : 'Favorites'}</h1>
          <p className="text-nflx-muted">{filtered.length} title{filtered.length !== 1 ? 's' : ''}</p>
        </div>
        <div className="relative">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-nflx-muted" />
          <input value={query} onChange={(e) => setQuery(e.target.value)}
                 placeholder="Search…"
                 className="input-field pl-9 w-64" />
        </div>
      </motion.div>

      {/* Tabs */}
      <div className="flex gap-1 bg-nflx-panel2 p-1 rounded-xl mb-6 w-fit">
        {[['watchlist', 'Watchlist', Bookmark], ['favorites', 'Favorites', '⭐']].map(([k, l, Icon]) => (
          <button key={k} onClick={() => setTab(k)}
                  className={`px-4 py-2 text-sm rounded-lg transition flex items-center gap-2
                             ${tab === k ? 'bg-nflx-accent text-white shadow' : 'text-nflx-muted hover:text-nflx-text'}`}>
            {typeof Icon === 'string' ? <span>{Icon}</span> : <Icon size={14} />}
            {l}
          </button>
        ))}
      </div>

      {/* Items */}
      {loading ? (
        <div className="text-center text-nflx-muted py-12">Loading…</div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-16 text-nflx-muted">
          <Bookmark size={40} className="mx-auto mb-3 opacity-30" />
          <p>No {tab} yet. Save titles from the chat to see them here.</p>
        </div>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <AnimatePresence>
            {filtered.map((src, i) => (
              <motion.div key={src.show_id} layout
                          initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
                          exit={{ opacity: 0, scale: 0.9 }}
                          transition={{ delay: i * 0.03 }}
                          className="relative group">
                <SourceCard src={src} idx={i} />
                <div className="absolute top-2 right-2 flex gap-1 opacity-0 group-hover:opacity-100 transition">
                  <button onClick={() => remove(src)}
                          className="p-1.5 rounded-md bg-red-500/80 text-white hover:bg-red-500 transition"
                          title="Remove">
                    <Trash2 size={12} />
                  </button>
                  {tab === 'watchlist' && (
                    <button onClick={() => moveToFavorites(src)}
                            className="p-1.5 rounded-md bg-yellow-500/80 text-white hover:bg-yellow-500 transition"
                            title="Move to favorites">
                      ⭐
                    </button>
                  )}
                </div>
              </motion.div>
            ))}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
