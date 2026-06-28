import { motion } from 'framer-motion';

export default function LoadingScreen() {
  return (
    <div className="grid h-screen w-screen place-items-center bg-nflx-bg">
      <motion.div
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.4 }}
        className="text-center"
      >
        <div className="mx-auto w-16 h-16 bg-nflx-accent rounded-2xl grid place-items-center
                        text-white text-2xl font-black shadow-2xl shadow-nflx-accent/40">
          N
        </div>
        <p className="mt-4 text-nflx-muted text-sm">Loading NetflixGPT…</p>
      </motion.div>
    </div>
  );
}
