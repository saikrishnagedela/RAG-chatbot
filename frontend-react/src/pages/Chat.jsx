import { useEffect, useRef, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Send, Mic, Square, Sparkles } from 'lucide-react';
import toast from 'react-hot-toast';
import ChatMessage from '../components/ChatMessage';
import TypingIndicator from '../components/TypingIndicator';
import ChatSidebar from '../components/ChatSidebar';
import { streamChat, sendChat, saveTitle } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useChatStore } from '../store/chatStore';

const QUICK = [
  '📺 Recommend Indian TV shows',
  '🌿 Nature documentaries',
  '🇰🇷 Korean dramas after 2018',
  '💥 Action movies from 2020',
  '🎬 Christopher Nolan movies',
  '😂 Best comedy specials',
];

export default function Chat() {
  const { user } = useAuth();
  const {
    chats, activeChatId, setActiveChat, newChat, fetchChat, saveMessage, bumpChat,
  } = useChatStore();

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(new Set());
  const [bookmarks, setBookmarks] = useState(new Set());
  const scrollRef = useRef(null);

  // ----------------------------------------------------------------------
  // Restore the previously active chat on first mount (from localStorage).
  // ----------------------------------------------------------------------
  useEffect(() => {
    (async () => {
      if (!activeChatId) return;
      try {
        const data = await fetchChat(activeChatId);
        if (data?.messages?.length) {
          setMessages(
            data.messages.map((m) => ({
              id: m.id, role: m.role, content: m.content, sources: m.sources,
            }))
          );
        }
      } catch (e) { /* empty */ }
    })();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ----------------------------------------------------------------------
  // When the user clicks a different chat in the sidebar.
  // ----------------------------------------------------------------------
  async function handleSelectChat(id) {
    setActiveChat(id);
    setMessages([]);
    if (!id) return;
    try {
      const data = await fetchChat(id);
      if (data?.messages?.length) {
        setMessages(
          data.messages.map((m) => ({
            id: m.id, role: m.role, content: m.content, sources: m.sources,
          }))
        );
      }
    } catch (e) {
      toast.error("Couldn't load that conversation.");
    }
  }

  // ----------------------------------------------------------------------
  // Auto-scroll
  // ----------------------------------------------------------------------
  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight, behavior: 'smooth',
    });
  }, [messages, busy]);

  // ----------------------------------------------------------------------
  // Streaming chat
  // ----------------------------------------------------------------------
  async function ask(q) {
    q = (q || '').trim();
    if (!q || busy) return;

    // If we have no active chat yet (guest or brand-new user), create one.
    let chatId = activeChatId;
    if (!chatId && user) {
      try {
        const sess = await newChat("New chat");
        chatId = sess.id;
      } catch (e) { /* fall through — stream anonymously */ }
    }

    setBusy(true);
    setInput('');
    const userMsg = { role: 'user', content: q, id: Date.now() };
    const botMsg  = { role: 'bot',  content: '', sources: [], id: Date.now() + 1 };
    setMessages((m) => [...m, userMsg, botMsg]);

    try {
      // Stream tokens.
      for await (const { event, data } of streamChat(q)) {
        if (event === 'sources') {
          setMessages((m) => {
            const copy = [...m];
            copy[copy.length - 1] = { ...copy[copy.length - 1], sources: data };
            return copy;
          });
        } else if (event === 'token') {
          setMessages((m) => {
            const copy = [...m];
            const cur = copy[copy.length - 1];
            copy[copy.length - 1] = {
              ...cur,
              content: (cur.content || '') + (typeof data === 'string' ? data : ''),
            };
            return copy;
          });
        }
      }

      // Persist messages to the backend if we have a chat id.
      if (chatId && user) {
        const finalMessages = [...messages, userMsg, botMsg];
        const lastBot = finalMessages[finalMessages.length - 1];
        await saveMessage(chatId, { role: "user", content: q });
        await saveMessage(chatId, {
          role: "bot", content: lastBot.content || "",
          sources: lastBot.sources || [],
        });
        bumpChat(chatId);
      }
    } catch (e) {
      // Fallback to non-streaming.
      try {
        const r = await sendChat(q);
        setMessages((m) => {
          const copy = [...m];
          copy[copy.length - 1] = { ...copy[copy.length - 1], content: r.answer, sources: r.sources };
          return copy;
        });
        if (chatId && user) {
          await saveMessage(chatId, { role: "user", content: q });
          await saveMessage(chatId, { role: "bot", content: r.answer, sources: r.sources });
          bumpChat(chatId);
        }
      } catch (e2) {
        setMessages((m) => {
          const copy = [...m];
          copy[copy.length - 1] = { ...copy[copy.length - 1], content: `⚠️ ${e2.userMessage || e2.message}` };
          return copy;
        });
      }
    } finally {
      setBusy(false);
    }
  }

  async function regenerate() {
    const lastUserIdx = [...messages].reverse().findIndex((m) => m.role === 'user');
    if (lastUserIdx === -1) return;
    const lastUser = messages[messages.length - 1 - lastUserIdx];
    const cutAt = messages.lastIndexOf(lastUser);
    setMessages(messages.slice(0, cutAt + 1));
    ask(lastUser.content);
  }

  async function handleSave(src) {
    const sid = src.show_id;
    try {
      await saveTitle(`guest-${user?.id || 'anon'}`, src);
      setSaved((s) => new Set([...s, sid]));
      toast.success('Saved ✓');
    } catch (e) { toast.error(e.userMessage || 'Save failed'); }
  }

  function handleBookmark(id) {
    setBookmarks((b) => {
      const copy = new Set(b);
      if (copy.has(id)) copy.delete(id); else copy.add(id);
      return copy;
    });
  }

  function handleShare(src) {
    const url = `${window.location.origin}/?title=${src.show_id}`;
    navigator.clipboard.writeText(url).then(() => toast.success('Share link copied'));
  }

  function startVoice() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return toast.error('Voice not supported');
    const r = new SR();
    r.lang = 'en-US'; r.interimResults = true;
    r.onresult = (e) => {
      let txt = '';
      for (let i = e.resultIndex; i < e.results.length; i++) txt += e.results[i][0].transcript;
      setInput(txt);
    };
    r.onend = () => { if (input.trim()) ask(input); };
    r.start();
    toast('Listening…');
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(input); }
  }

  function stop() {
    setBusy(false);
  }

  return (
    <div className="flex h-full">
      {/* ChatGPT-style history sidebar */}
      <ChatSidebar onSelectChat={handleSelectChat} />

      {/* Main chat column */}
      <main className="flex-1 flex flex-col min-w-0">
        <header className="border-b border-white/5 px-6 py-4 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold">
              {chats.find((c) => c.id === activeChatId)?.title || "New chat"}
            </h2>
            <p className="text-xs text-nflx-muted flex items-center gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-nflx-green animate-pulse" />
              Online · Retrieval-Augmented Generation
            </p>
          </div>
          <div className="text-xs text-nflx-muted flex items-center gap-1">
            <Sparkles size={14} className="text-nflx-accent2" /> Streaming with FAISS
          </div>
        </header>

        <div ref={scrollRef} className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
          {messages.length === 0 && (
            <div className="max-w-2xl mx-auto text-center mt-12 animate-fade-in">
              <div className="text-5xl mb-3">🎬</div>
              <h1 className="text-2xl font-bold mb-2">
                Hi {user?.display_name || "there"} 👋
              </h1>
              <p className="text-nflx-muted mb-6">
                Ask me anything about the Netflix catalogue. I can recommend by genre,
                country, year, director, or vibe.
              </p>
              <div className="flex flex-wrap gap-2 justify-center">
                {QUICK.map((q) => (
                  <button key={q} onClick={() => ask(q.replace(/^[^ ]+ /, ''))}
                          className="bg-nflx-panel border border-white/10 px-3 py-2 rounded-full text-sm
                                     hover:border-nflx-accent hover:bg-nflx-accent/10 transition">
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          <AnimatePresence>
            {messages.map((m, i) => (
              <ChatMessage key={m.id || i} msg={m}
                           onRegenerate={i === messages.length - 1 ? regenerate : undefined}
                           onSave={handleSave}
                           onShare={handleShare}
                           isSaved={(id) => saved.has(id)}
                           isBookmarked={(id) => bookmarks.has(id)}
                           onBookmark={handleBookmark} />
            ))}
          </AnimatePresence>

          {busy && messages[messages.length - 1]?.content === '' && <TypingIndicator />}
        </div>

        {/* Composer */}
        <div className="border-t border-white/5 px-6 py-4 bg-nflx-bg2/80 backdrop-blur">
          <form onSubmit={(e) => { e.preventDefault(); ask(input); }}
                className="flex items-end gap-2 max-w-3xl mx-auto">
            <button type="button" onClick={startVoice}
                    className="p-3 rounded-xl text-nflx-muted hover:text-nflx-text hover:bg-nflx-panel transition"
                    title="Voice input">
              <Mic size={18} />
            </button>
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask me anything about Netflix titles…   (Enter to send · Shift+Enter for newline)"
              rows={1}
              className="input-field resize-none max-h-32"
              style={{ height: 'auto', minHeight: '44px' }}
            />
            {busy ? (
              <button type="button" onClick={stop}
                      className="p-3 rounded-xl bg-red-500/15 text-red-400 hover:bg-red-500 hover:text-white transition"
                      title="Stop">
                <Square size={18} />
              </button>
            ) : (
              <button type="submit" disabled={!input.trim()}
                      className="p-3 rounded-xl bg-gradient-to-br from-nflx-accent to-[#b20710] text-white
                                 disabled:opacity-40 disabled:cursor-not-allowed hover:brightness-110 active:scale-95 transition">
                <Send size={18} />
              </button>
            )}
          </form>
        </div>
      </main>
    </div>
  );
}
