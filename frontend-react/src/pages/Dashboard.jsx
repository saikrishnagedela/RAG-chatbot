import { useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { Film, Tv, Sparkles, Globe2, Star, BarChart3 } from 'lucide-react';
import { getStats } from '../api/client';

export default function Dashboard() {
  const [stats, setStats] = useState(null);
  const chartRefs = { type: useRef(null), genre: useRef(null), year: useRef(null),
                     rating: useRef(null), country: useRef(null) };
  const chartsRef = useRef({});

  useEffect(() => {
    loadStats();
    const id = setInterval(loadStats, 60_000);
    return () => clearInterval(id);
  }, []);

  async function loadStats() {
    try {
      const s = await getStats();
      setStats(s);
      renderCharts(s);
    } catch (e) {
      console.error(e);
    }
  }

  function renderCharts(s) {
    if (typeof window === 'undefined' || !window.Chart) return;
    const C = window.Chart;
    const palette = ['#e50914', '#3b82f6', '#22c55e', '#f5c518', '#a855f7', '#06b6d4'];

    const ensure = (key, cfg) => {
      if (chartsRef.current[key]) chartsRef.current[key].destroy();
      if (chartRefs[key].current) chartsRef.current[key] = new C(chartRefs[key].current, cfg);
    };

    ensure('type', {
      type: 'doughnut',
      data: {
        labels: ['Movies', 'TV Shows'],
        datasets: [{ data: [s.movie_count, s.tvshow_count],
                     backgroundColor: [palette[0], palette[1]], borderWidth: 0 }],
      },
      options: { responsive: true, maintainAspectRatio: false,
                 plugins: { legend: { labels: { color: '#e9e9ee' } } }, cutout: '65%' },
    });

    const genreEntries = Object.entries(s.top_genres).slice(0, 10);
    ensure('genre', {
      type: 'bar',
      data: { labels: genreEntries.map((e) => e[0]),
              datasets: [{ data: genreEntries.map((e) => e[1]),
                           backgroundColor: palette[2], borderRadius: 4 }] },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false,
                 plugins: { legend: { display: false } },
                 scales: { x: { ticks: { color: '#8a8aa0' }, grid: { color: 'rgba(255,255,255,0.05)' } },
                           y: { ticks: { color: '#8a8aa0' }, grid: { display: false } } } },
    });

    const yearEntries = Object.entries(s.yearly_additions).sort();
    ensure('year', {
      type: 'line',
      data: { labels: yearEntries.map((e) => e[0]),
              datasets: [{ data: yearEntries.map((e) => e[1]),
                           borderColor: palette[0], backgroundColor: 'rgba(229,9,20,0.15)',
                           fill: true, tension: 0.35, pointRadius: 3 }] },
      options: { responsive: true, maintainAspectRatio: false,
                 plugins: { legend: { display: false } },
                 scales: { x: { ticks: { color: '#8a8aa0' }, grid: { color: 'rgba(255,255,255,0.05)' } },
                           y: { ticks: { color: '#8a8aa0' }, grid: { color: 'rgba(255,255,255,0.05)' }, beginAtZero: true } } },
    });

    const ratingEntries = Object.entries(s.ratings_distribution).slice(0, 10);
    ensure('rating', {
      type: 'bar',
      data: { labels: ratingEntries.map((e) => e[0]),
              datasets: [{ data: ratingEntries.map((e) => e[1]),
                           backgroundColor: palette[3], borderRadius: 4 }] },
      options: { responsive: true, maintainAspectRatio: false,
                 plugins: { legend: { display: false } },
                 scales: { x: { ticks: { color: '#8a8aa0' }, grid: { color: 'rgba(255,255,255,0.05)' } },
                           y: { ticks: { color: '#8a8aa0' }, grid: { color: 'rgba(255,255,255,0.05)' }, beginAtZero: true } } },
    });

    const countryEntries = Object.entries(s.top_countries).slice(0, 10);
    ensure('country', {
      type: 'bar',
      data: { labels: countryEntries.map((e) => e[0]),
              datasets: [{ data: countryEntries.map((e) => e[1]),
                           backgroundColor: palette[1], borderRadius: 4 }] },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false,
                 plugins: { legend: { display: false } },
                 scales: { x: { ticks: { color: '#8a8aa0' }, grid: { color: 'rgba(255,255,255,0.05)' } },
                           y: { ticks: { color: '#8a8aa0' }, grid: { display: false } } } },
    });
  }

  if (!stats) {
    return (
      <div className="grid place-items-center h-full">
        <div className="text-center text-nflx-muted">
          <div className="w-8 h-8 mx-auto border-2 border-nflx-accent border-t-transparent rounded-full animate-spin mb-3" />
          Loading dashboard…
        </div>
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto px-6 py-6">
      <motion.div initial={{ opacity: 0, y: -10 }} animate={{ opacity: 1, y: 0 }} className="mb-6">
        <h1 className="text-3xl font-extrabold bg-gradient-to-r from-white to-white/60 bg-clip-text text-transparent">
          Catalogue at a glance
        </h1>
        <p className="text-nflx-muted">Live stats across <span className="text-nflx-accent2 font-bold">{stats.total_titles.toLocaleString()}</span> Netflix titles</p>
      </motion.div>

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <Kpi icon={Film}      label="Total titles" value={stats.total_titles} accent="accent" />
        <Kpi icon={Sparkles}  label="Movies"       value={stats.movie_count}  pct={(stats.movie_count / stats.total_titles * 100).toFixed(1) + '%'} accent="accent" />
        <Kpi icon={Tv}        label="TV Shows"     value={stats.tvshow_count}  pct={(stats.tvshow_count / stats.total_titles * 100).toFixed(1) + '%'} accent="blue" />
        <Kpi icon={BarChart3} label="Chats today"  value={(stats.analytics?.total_chats || 0) + (stats.analytics?.total_chat_streams || 0)} accent="gold" />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <ChartCard title="Movies vs TV Shows"  height={260}><canvas ref={chartRefs.type} /></ChartCard>
        <ChartCard title="Top genres"          height={260}><canvas ref={chartRefs.genre} /></ChartCard>
        <ChartCard title="Content added by year" height={260} wide><canvas ref={chartRefs.year} /></ChartCard>
        <ChartCard title="Ratings distribution"  height={260}><canvas ref={chartRefs.rating} /></ChartCard>
        <ChartCard title="Top countries"         height={260}><canvas ref={chartRefs.country} /></ChartCard>
      </div>
    </div>
  );
}

function Kpi({ icon: Icon, label, value, pct, accent = 'accent' }) {
  const colors = {
    accent: 'border-nflx-accent',
    blue:   'border-blue-500',
    gold:   'border-nflx-gold',
  };
  return (
    <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                className={`glass-card p-4 border-t-2 ${colors[accent]}`}>
      <div className="flex items-center justify-between">
        <span className="text-xs text-nflx-muted uppercase tracking-wider">{label}</span>
        <Icon size={16} className="text-nflx-muted" />
      </div>
      <div className="text-3xl font-extrabold mt-2">{(value || 0).toLocaleString()}</div>
      {pct && <div className="text-xs text-nflx-muted">{pct} of catalogue</div>}
    </motion.div>
  );
}

function ChartCard({ title, children, height = 260, wide }) {
  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}
                className={`glass-card p-4 ${wide ? 'lg:col-span-2' : ''}`} style={{ minHeight: height }}>
      <h3 className="text-sm font-semibold mb-3">{title}</h3>
      <div style={{ height }}>{children}</div>
    </motion.div>
  );
}
