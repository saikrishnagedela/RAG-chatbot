import { useState } from 'react';
import { motion } from 'framer-motion';
import { Copy, RefreshCw, ThumbsUp, ThumbsDown, Volume2, Bookmark, Share2 } from 'lucide-react';
import { marked } from 'marked';
import clsx from 'clsx';
import SourceCard from './SourceCard';
import toast from 'react-hot-toast';

marked.setOptions({ breaks: true, gfm: true });

function renderMarkdown(text) {
  if (!text) return '';
  // marked.parse is synchronous by default but returns a Promise when async option is set.
  const out = marked.parse(text);
  return typeof out === 'string' ? out : '';
}

export default function ChatMessage({ msg, onRegenerate, onSave, onShare, isSaved, isBookmarked, onBookmark }) {
  const isBot = msg.role === 'bot';
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(msg.content || '');
      setCopied(true);
      toast.success('Copied to clipboard');
      setTimeout(() => setCopied(false), 1500);
    } catch { toast.error('Copy failed'); }
  }

  function speak() {
    if (!('speechSynthesis' in window)) return toast.error('Speech not supported');
    const u = new SpeechSynthesisUtterance(msg.content || '');
    window.speechSynthesis.speak(u);
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
      className={clsx("flex gap-3 max-w-3xl", isBot ? "" : "ml-auto flex-row-reverse")}
    >
      <div className={clsx(
        "w-9 h-9 shrink-0 rounded-lg grid place-items-center text-lg",
        isBot ? "bg-nflx-panel" : "bg-gradient-to-br from-indigo-500 to-purple-600"
      )}>
        {isBot ? '🎬' : '🧑'}
      </div>

      <div className="flex flex-col gap-1 max-w-full">
        <div className={clsx(
          "px-4 py-3 rounded-2xl border",
          isBot ? "bg-nflx-panel/70 border-white/5 prose prose-invert prose-sm max-w-none" : "bg-gradient-to-br from-nflx-accent to-[#b20710] text-white border-transparent"
        )}>
          {isBot ? (
            <div dangerouslySetInnerHTML={{ __html: renderMarkdown(msg.content) }} />
          ) : (
            <p className="whitespace-pre-wrap">{msg.content}</p>
          )}
        </div>

        {/* Sources */}
        {isBot && msg.sources?.length > 0 && (
          <details open className="border-t border-dashed border-white/10 mt-2 pt-2">
            <summary className="cursor-pointer text-xs text-nflx-muted hover:text-nflx-text transition">
              🎬 {msg.sources.length} title{msg.sources.length > 1 ? 's' : ''} found
            </summary>
            <div className="grid sm:grid-cols-2 gap-2 mt-3">
              {msg.sources.map((src, i) => (
                <SourceCard key={src.show_id || i} src={src} idx={i}
                            isSaved={isSaved?.(src.show_id)}
                            onSave={onSave}
                            onShare={onShare} />
              ))}
            </div>
          </details>
        )}

        {/* Actions */}
        {isBot && (
          <div className="flex gap-1 opacity-0 hover:opacity-100 transition mt-1">
            <button onClick={copy} title="Copy"
                    className="p-1.5 rounded-md text-nflx-muted hover:text-nflx-text hover:bg-nflx-panel transition">
              <Copy size={14} /> {copied && <span className="text-[10px] ml-1">Copied</span>}
            </button>
            <button onClick={onRegenerate} title="Regenerate"
                    className="p-1.5 rounded-md text-nflx-muted hover:text-nflx-text hover:bg-nflx-panel transition">
              <RefreshCw size={14} />
            </button>
            <button title="Like" className="p-1.5 rounded-md text-nflx-muted hover:text-nflx-green hover:bg-nflx-panel transition">
              <ThumbsUp size={14} />
            </button>
            <button title="Dislike" className="p-1.5 rounded-md text-nflx-muted hover:text-red-400 hover:bg-nflx-panel transition">
              <ThumbsDown size={14} />
            </button>
            <button onClick={speak} title="Read aloud"
                    className="p-1.5 rounded-md text-nflx-muted hover:text-nflx-text hover:bg-nflx-panel transition">
              <Volume2 size={14} />
            </button>
            {msg.id && (
              <button onClick={() => onBookmark?.(msg.id)}
                      className={clsx("p-1.5 rounded-md hover:bg-nflx-panel transition",
                                      isBookmarked?.(msg.id) ? "text-nflx-gold" : "text-nflx-muted hover:text-nflx-gold")}
                      title="Bookmark">
                <Bookmark size={14} fill={isBookmarked?.(msg.id) ? "currentColor" : "none"} />
              </button>
            )}
          </div>
        )}
      </div>
    </motion.div>
  );
}
