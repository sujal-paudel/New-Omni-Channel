"use client";

import {
  FormEvent,
  KeyboardEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  Bell,
  Check,
  ChevronDown,
  FileText,
  Headphones,
  Image as ImageIcon,
  Instagram,
  LoaderCircle,
  LogOut,
  MessageCircle,
  Moon,
  Paperclip,
  Search,
  Send,
  Sun,
  Volume2,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import { connectAdminSocket, sendTyping } from "@/lib/websocket";
import type {
  Channel,
  Conversation,
  Customer,
  Message,
  RealtimeEvent,
  Tag,
  User,
} from "@/types/api";

const channelLabel: Record<Channel, string> = {
  instagram: "Instagram",
  messenger: "Messenger",
  livechat: "Live Chat",
};

function formatTime(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function ChannelMark({ channel }: { channel: Channel }) {
  const className =
    "absolute -bottom-1 -right-1 grid h-5 w-5 place-items-center rounded-full border-2 border-card bg-white text-slate-600";
  return (
    <span className={className} title={channelLabel[channel]}>
      {channel === "instagram" ? (
        <Instagram size={11} />
      ) : channel === "messenger" ? (
        <MessageCircle size={11} />
      ) : (
        <Headphones size={11} />
      )}
    </span>
  );
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function Inbox() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [customerSearchMatches, setCustomerSearchMatches] = useState<Customer[]>(
    [],
  );
  const [tags, setTags] = useState<Tag[]>([]);
  const [customerTags, setCustomerTags] = useState<Tag[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [messageMatches, setMessageMatches] = useState<Message[]>([]);
  const [channelFilter, setChannelFilter] = useState<Channel | "all">("all");
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);
  const [darkMode, setDarkMode] = useState(false);
  const [soundOn, setSoundOn] = useState(false);
  const [notificationsOn, setNotificationsOn] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const lastTypingSentAtRef = useRef(0);
  const typingTimerRef = useRef<number | null>(null);

  const loadWorkspace = useCallback(async () => {
    const [currentUser, nextConversations, nextCustomers, nextTags] = await Promise.all([
      api.currentUser(),
      api.conversations(),
      api.customers(),
      api.tags(),
    ]);
    setUser(currentUser);
    setConversations(nextConversations);
    setCustomers(nextCustomers);
    setTags(nextTags);
    setSelectedId((current) =>
      current && nextConversations.some((item) => item.id === current)
        ? current
        : (nextConversations[0]?.id ?? null),
    );
  }, []);

  useEffect(() => {
    let active = true;
    loadWorkspace()
      .catch((reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) {
          router.replace("/login");
        } else {
          setError(
            reason instanceof Error ? reason.message : "Unable to load inbox.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    const storedTheme = window.localStorage.getItem("omni-theme");
    setDarkMode(storedTheme === "dark");
    return () => {
      active = false;
    };
  }, [loadWorkspace, router]);

  useEffect(() => {
    document.documentElement.dataset.theme = darkMode ? "dark" : "light";
    window.localStorage.setItem("omni-theme", darkMode ? "dark" : "light");
  }, [darkMode]);

  const selectedConversation = useMemo(
    () => conversations.find((item) => item.id === selectedId) ?? null,
    [conversations, selectedId],
  );
  const selectedCustomer = useMemo(
    () =>
      [...customers, ...customerSearchMatches].find(
        (customer) => customer.id === selectedConversation?.customer_id,
      ) ?? null,
    [customerSearchMatches, customers, selectedConversation],
  );

  useEffect(() => {
    setIsTyping(false);
  }, [selectedId]);

  useEffect(() => {
    if (!selectedCustomer) {
      setCustomerTags([]);
      return;
    }
    let active = true;
    api
      .customerTags(selectedCustomer.id)
      .then((result) => {
        if (active) setCustomerTags(result);
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(
            reason instanceof Error ? reason.message : "Unable to load customer tags.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [selectedCustomer]);

  useEffect(() => {
    if (!selectedId) {
      setMessages([]);
      return;
    }
    let active = true;
    Promise.all([api.messages(selectedId), api.markRead(selectedId)])
      .then(([conversationMessages]) => {
        if (active) setMessages(conversationMessages);
        setConversations((current) =>
          current.map((conversation) =>
            conversation.id === selectedId
              ? { ...conversation, unread_count: 0 }
              : conversation,
          ),
        );
      })
      .catch((reason: unknown) => {
        if (active) {
          setError(
            reason instanceof Error
              ? reason.message
              : "Unable to load conversation messages.",
          );
        }
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  const handleRealtimeEvent = useCallback(
    (event: RealtimeEvent) => {
      if (
        event.event === "typing" &&
        event.conversation_id === selectedId
      ) {
        setIsTyping(event.is_typing === true);
        if (typingTimerRef.current !== null) {
          window.clearTimeout(typingTimerRef.current);
        }
        if (event.is_typing) {
          typingTimerRef.current = window.setTimeout(
            () => setIsTyping(false),
            2500,
          );
        }
        return;
      }
      if (event.event === "new_message") {
        void loadWorkspace().catch(() => undefined);
        if (
          (event.conversation_id ?? event.message?.conversation_id) ===
            selectedId &&
          selectedId
        ) {
          void api.messages(selectedId).then(setMessages).catch(() => undefined);
        }
        if (event.message?.direction === "inbound") {
          if (
            notificationsOn &&
            document.visibilityState === "hidden" &&
            "Notification" in window &&
            Notification.permission === "granted"
          ) {
            new Notification("New customer message", {
              body: event.message.content ?? "A new attachment was received.",
            });
          }
          if (soundOn) {
            const audio = new AudioContext();
            const oscillator = audio.createOscillator();
            const gain = audio.createGain();
            oscillator.connect(gain);
            gain.connect(audio.destination);
            oscillator.frequency.value = 660;
            gain.gain.setValueAtTime(0.08, audio.currentTime);
            gain.gain.exponentialRampToValueAtTime(
              0.001,
              audio.currentTime + 0.18,
            );
            oscillator.start();
            oscillator.stop(audio.currentTime + 0.18);
            oscillator.onended = () => void audio.close();
          }
        }
      }
    },
    [loadWorkspace, notificationsOn, selectedId, soundOn],
  );

  useEffect(() => {
    if (!user) return;
    const socket = connectAdminSocket(handleRealtimeEvent, () => undefined);
    socketRef.current = socket;
    return () => {
      socket.close();
      socketRef.current = null;
    };
  }, [handleRealtimeEvent, user]);

  useEffect(() => {
    if (query.trim().length < 3) {
      setMessageMatches([]);
      setCustomerSearchMatches([]);
      return;
    }
    const timer = window.setTimeout(() => {
      Promise.all([
        api.searchMessages(query.trim()),
        api.customers(query.trim()),
      ])
        .then(([matchedMessages, matchedCustomers]) => {
          setMessageMatches(matchedMessages);
          setCustomerSearchMatches(matchedCustomers);
        })
        .catch((reason: unknown) => {
          setMessageMatches([]);
          setCustomerSearchMatches([]);
          setError(
            reason instanceof Error
              ? reason.message
              : "Search is unavailable. Initialize the database indexes and retry.",
          );
        });
    }, 350);
    return () => window.clearTimeout(timer);
  }, [query]);

  const filteredConversations = useMemo(() => {
    const normalized = query.trim().toLocaleLowerCase();
    const matchingMessageConversations = new Set(
      messageMatches.map((message) => message.conversation_id),
    );
    return conversations
      .filter(
        (conversation) =>
          channelFilter === "all" || conversation.channel === channelFilter,
      )
      .filter((conversation) => {
        if (!normalized) return true;
        const customer = [...customers, ...customerSearchMatches].find(
          (item) => item.id === conversation.customer_id,
        );
        return (
          customer?.name.toLocaleLowerCase().includes(normalized) ||
          customer?.email?.toLocaleLowerCase().includes(normalized) ||
          customerSearchMatches.some(
            (item) => item.id === conversation.customer_id,
          ) ||
          matchingMessageConversations.has(conversation.id)
        );
      })
      .sort((left, right) =>
        (right.last_message_at ?? "").localeCompare(left.last_message_at ?? ""),
      );
  }, [
    channelFilter,
    conversations,
    customerSearchMatches,
    customers,
    messageMatches,
    query,
  ]);

  async function sendText(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedId || !draft.trim() || sending) return;
    const content = draft.trim();
    setDraft("");
    setSending(true);
    setError("");
    sendTyping(socketRef.current, selectedId, false);
    try {
      const sent = await api.sendMessage(selectedId, { content, type: "text" });
      setMessages((current) =>
        current.some((message) => message.id === sent.id)
          ? current
          : [...current, sent],
      );
      await loadWorkspace();
    } catch (reason) {
      setDraft(content);
      setError(
        reason instanceof Error ? reason.message : "Unable to send message.",
      );
    } finally {
      setSending(false);
    }
  }

  async function uploadAndSend(file: File | undefined) {
    if (!file || !selectedId || sending) return;
    setSending(true);
    setError("");
    try {
      const attachment = await api.upload(file);
      const type = file.type.startsWith("image/")
        ? "image"
        : file.type.startsWith("video/")
          ? "video"
          : "file";
      const sent = await api.sendMessage(selectedId, {
        type,
        attachment_url: attachment.file_url,
      });
      setMessages((current) =>
        current.some((message) => message.id === sent.id)
          ? current
          : [...current, sent],
      );
      await loadWorkspace();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Unable to upload attachment.",
      );
    } finally {
      setSending(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function assignTag(tagId: string) {
    if (!selectedCustomer || !tagId) return;
    try {
      await api.assignTag(selectedCustomer.id, tagId);
      setCustomerTags(await api.customerTags(selectedCustomer.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to assign tag.");
    }
  }

  async function removeTag(tagId: string) {
    if (!selectedCustomer) return;
    try {
      await api.removeTag(selectedCustomer.id, tagId);
      setCustomerTags(await api.customerTags(selectedCustomer.id));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to remove tag.");
    }
  }

  async function signOut() {
    try {
      await api.logout();
      router.replace("/login");
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Unable to sign out cleanly.",
      );
    }
  }

  useEffect(
    () => () => {
      if (typingTimerRef.current !== null) {
        window.clearTimeout(typingTimerRef.current);
      }
    },
    [],
  );

  function setNotificationPermission() {
    if (!("Notification" in window)) {
      setError("Browser notifications are not supported in this browser.");
      return;
    }
    void Notification.requestPermission().then((permission) => {
      setNotificationsOn(permission === "granted");
    });
  }

  function handleDraftKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      event.currentTarget.form?.requestSubmit();
    }
  }

  function updateDraft(value: string) {
    setDraft(value);
    if (selectedId) {
      const typing = value.length > 0;
      if (
        !typing ||
        Date.now() - lastTypingSentAtRef.current > 1200
      ) {
        sendTyping(socketRef.current, selectedId, typing);
        lastTypingSentAtRef.current = Date.now();
      }
    }
  }

  if (loading) {
    return (
      <main className="grid min-h-screen place-items-center">
        <LoaderCircle className="animate-spin text-blue-600" size={28} />
      </main>
    );
  }

  return (
    <main className="flex h-screen min-h-[620px] flex-col overflow-hidden bg-background">
      <header className="flex h-[72px] shrink-0 items-center justify-between border-b bg-card px-5 lg:px-8">
        <div className="flex items-center gap-3">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-blue-600 text-white">
            <MessageCircle size={20} />
          </div>
          <div>
            <p className="font-semibold leading-tight">Omni Channel</p>
            <p className="text-xs text-slate-500">Unified inbox</p>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <Button
            aria-label="Toggle browser notifications"
            className={notificationsOn ? "text-blue-600" : "text-slate-500"}
            onClick={setNotificationPermission}
            size="icon"
            variant="ghost"
          >
            <Bell size={18} />
          </Button>
          <Button
            aria-label="Toggle sound notifications"
            className={soundOn ? "text-blue-600" : "text-slate-500"}
            onClick={() => setSoundOn((value) => !value)}
            size="icon"
            variant="ghost"
          >
            <Volume2 size={18} />
          </Button>
          <Button
            aria-label="Toggle dark mode"
            className="text-slate-500"
            onClick={() => setDarkMode((value) => !value)}
            size="icon"
            variant="ghost"
          >
            {darkMode ? <Sun size={18} /> : <Moon size={18} />}
          </Button>
          <div className="mx-2 hidden h-8 w-px bg-border sm:block" />
          <div className="hidden text-right sm:block">
            <p className="text-sm font-medium">{user?.full_name}</p>
            <p className="text-xs text-slate-500">Administrator</p>
          </div>
          <Button
            aria-label="Sign out"
            className="ml-1 text-slate-500"
            onClick={() => void signOut()}
            size="icon"
            variant="ghost"
          >
            <LogOut size={18} />
          </Button>
        </div>
      </header>

      {error && (
        <div
          className="flex shrink-0 items-center justify-between border-b border-red-200 bg-red-50 px-5 py-2 text-sm text-red-700"
          role="alert"
        >
          <span>{error}</span>
          <button
            aria-label="Dismiss error"
            onClick={() => setError("")}
            type="button"
          >
            <X size={15} />
          </button>
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[320px_minmax(0,1fr)_280px]">
        <aside className="flex min-h-0 flex-col border-r bg-card">
          <div className="border-b p-5">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h1 className="text-lg font-semibold">Inbox</h1>
                <p className="text-xs text-slate-500">
                  {conversations.length} conversations
                </p>
              </div>
              <Button
                className="text-slate-500"
                onClick={() => void loadWorkspace()}
                size="icon"
                variant="ghost"
                aria-label="Refresh inbox"
              >
                <LoaderCircle size={17} />
              </Button>
            </div>
            <label className="flex h-10 items-center gap-2 rounded-lg border bg-background px-3 text-slate-500">
              <Search size={16} />
              <input
                className="min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-slate-400"
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search people or messages"
                value={query}
              />
              {query && (
                <button
                  aria-label="Clear search"
                  className="hover:text-foreground"
                  onClick={() => setQuery("")}
                  type="button"
                >
                  <X size={14} />
                </button>
              )}
            </label>
            <div className="mt-3 flex gap-2 overflow-x-auto">
              {(["all", "instagram", "messenger", "livechat"] as const).map(
                (channel) => (
                  <button
                    className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium transition ${
                      channelFilter === channel
                        ? "bg-blue-600 text-white"
                        : "bg-muted text-slate-600 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-slate-700"
                    }`}
                    key={channel}
                    onClick={() => setChannelFilter(channel)}
                    type="button"
                  >
                    {channel === "all" ? "All" : channelLabel[channel]}
                  </button>
                ),
              )}
            </div>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-2">
            {filteredConversations.length === 0 ? (
              <div className="px-4 py-12 text-center">
                <MessageCircle className="mx-auto text-slate-300" size={26} />
                <p className="mt-3 text-sm font-medium">No conversations found</p>
                <p className="mt-1 text-xs text-slate-500">
                  New messages will appear here.
                </p>
              </div>
            ) : (
              filteredConversations.map((conversation) => {
                const customer = [...customers, ...customerSearchMatches].find(
                  (item) => item.id === conversation.customer_id,
                );
                const isSelected = selectedId === conversation.id;
                return (
                  <button
                    className={`flex w-full items-center gap-3 rounded-xl p-3 text-left transition ${
                      isSelected
                        ? "bg-blue-50 dark:bg-blue-950/40"
                        : "hover:bg-muted"
                    }`}
                    key={conversation.id}
                    onClick={() => setSelectedId(conversation.id)}
                    type="button"
                  >
                    <span className="relative grid h-11 w-11 shrink-0 place-items-center rounded-full bg-gradient-to-br from-blue-100 to-indigo-100 text-sm font-semibold text-blue-700 dark:from-slate-700 dark:to-slate-800 dark:text-blue-200">
                      {initials(customer?.name ?? "Customer")}
                      <ChannelMark channel={conversation.channel} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center justify-between gap-2">
                        <span className="truncate text-sm font-semibold">
                          {customer?.name ?? "Customer"}
                        </span>
                        <span className="shrink-0 text-[11px] text-slate-400">
                          {formatTime(conversation.last_message_at)}
                        </span>
                      </span>
                      <span className="mt-1 flex items-center justify-between gap-2">
                        <span className="truncate text-xs text-slate-500">
                          {channelLabel[conversation.channel]} ·{" "}
                          {conversation.status}
                        </span>
                        {conversation.unread_count > 0 && (
                          <span className="grid h-5 min-w-5 place-items-center rounded-full bg-blue-600 px-1 text-[10px] font-semibold text-white">
                            {conversation.unread_count}
                          </span>
                        )}
                      </span>
                    </span>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        <section className="flex min-h-0 min-w-0 flex-col bg-background">
          {selectedConversation && selectedCustomer ? (
            <>
              <div className="flex h-[72px] shrink-0 items-center justify-between border-b bg-card px-5">
                <div className="flex min-w-0 items-center gap-3">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-blue-100 text-sm font-semibold text-blue-700 dark:bg-slate-700 dark:text-blue-200">
                    {initials(selectedCustomer.name)}
                  </span>
                  <div className="min-w-0">
                    <h2 className="truncate text-sm font-semibold">
                      {selectedCustomer.name}
                    </h2>
                    <p className="truncate text-xs text-slate-500">
                      {isTyping
                        ? "Someone is typing..."
                        : (selectedCustomer.email ??
                          channelLabel[selectedConversation.channel])}
                    </p>
                  </div>
                </div>
                <Button className="text-slate-500" size="sm" variant="outline">
                  {selectedConversation.status}
                  <ChevronDown size={14} />
                </Button>
              </div>

              <div className="flex min-h-0 flex-1 flex-col-reverse gap-3 overflow-y-auto px-5 py-6">
                {messages.length === 0 ? (
                  <div className="m-auto max-w-xs text-center">
                    <div className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-blue-50 text-blue-600 dark:bg-blue-950/40">
                      <MessageCircle size={22} />
                    </div>
                    <p className="mt-4 text-sm font-medium">Start the conversation</p>
                    <p className="mt-1 text-xs leading-5 text-slate-500">
                      Messages from this customer will appear here.
                    </p>
                  </div>
                ) : (
                  [...messages].reverse().map((message) => {
                    const outgoing = message.direction === "outbound";
                    return (
                      <div
                        className={`flex ${outgoing ? "justify-end" : "justify-start"}`}
                        key={message.id}
                      >
                        <div
                          className={`max-w-[min(80%,560px)] rounded-2xl px-4 py-3 shadow-sm ${
                            outgoing
                              ? "rounded-br-md bg-blue-600 text-white"
                              : "rounded-bl-md border bg-card"
                          }`}
                        >
                          {message.deleted ? (
                            <p className="text-sm italic opacity-70">
                              Message deleted
                            </p>
                          ) : message.attachment_url ? (
                            message.type === "image" ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                alt={message.content ?? "Attached image"}
                                className="max-h-72 rounded-lg object-cover"
                                src={message.attachment_url}
                              />
                            ) : (
                              <a
                                className="flex items-center gap-2 text-sm underline"
                                href={message.attachment_url}
                                rel="noreferrer"
                                target="_blank"
                              >
                                <FileText size={16} />
                                Open {message.type}
                              </a>
                            )
                          ) : (
                            <p className="whitespace-pre-wrap break-words text-sm leading-6">
                              {message.content}
                            </p>
                          )}
                          <div
                            className={`mt-1 flex items-center justify-end gap-1 text-[10px] ${
                              outgoing ? "text-blue-100" : "text-slate-400"
                            }`}
                          >
                            {formatTime(message.created_at)}
                            {outgoing && <Check size={12} />}
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>

              <form className="border-t bg-card p-4" onSubmit={sendText}>
                <div className="rounded-xl border bg-background p-2">
                  <textarea
                    className="max-h-32 min-h-12 w-full resize-y bg-transparent px-2 py-1 text-sm leading-6 outline-none placeholder:text-slate-400"
                    onChange={(event) => updateDraft(event.target.value)}
                    onKeyDown={handleDraftKey}
                    placeholder="Write a reply..."
                    value={draft}
                    rows={2}
                  />
                  <div className="flex items-center justify-between border-t px-1 pt-2">
                    <div className="flex items-center gap-1">
                      <input
                        accept="image/*,video/*,.pdf,.txt,.doc,.docx"
                        className="hidden"
                        onChange={(event) =>
                          void uploadAndSend(event.target.files?.[0])
                        }
                        ref={fileInputRef}
                        type="file"
                      />
                      <Button
                        aria-label="Attach file"
                        className="text-slate-500"
                        onClick={() => fileInputRef.current?.click()}
                        size="icon"
                        type="button"
                        variant="ghost"
                      >
                        <Paperclip size={17} />
                      </Button>
                      <span className="hidden text-xs text-slate-400 sm:inline">
                        Enter to send · attachments up to 20 MB
                      </span>
                    </div>
                    <Button disabled={!draft.trim() || sending} size="sm" type="submit">
                      {sending ? (
                        <LoaderCircle className="animate-spin" size={15} />
                      ) : (
                        <Send size={15} />
                      )}
                      Send
                    </Button>
                  </div>
                </div>
              </form>
            </>
          ) : (
            <div className="grid flex-1 place-items-center p-8 text-center">
              <div>
                <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-card text-slate-400 shadow-sm">
                  <ImageIcon size={25} />
                </div>
                <h2 className="mt-4 text-base font-semibold">Your inbox is ready</h2>
                <p className="mt-1 text-sm text-slate-500">
                  Select a conversation to view messages.
                </p>
              </div>
            </div>
          )}
        </section>

        <aside className="hidden min-h-0 flex-col border-l bg-card xl:flex">
          {selectedCustomer && selectedConversation ? (
            <>
              <div className="border-b px-5 py-5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Customer profile
                </p>
                <div className="mt-5 flex flex-col items-center text-center">
                  <span className="grid h-16 w-16 place-items-center rounded-full bg-gradient-to-br from-blue-100 to-indigo-100 text-lg font-semibold text-blue-700 dark:from-slate-700 dark:to-slate-800 dark:text-blue-200">
                    {initials(selectedCustomer.name)}
                  </span>
                  <h3 className="mt-3 font-semibold">{selectedCustomer.name}</h3>
                  <span className="mt-2 rounded-full bg-muted px-2.5 py-1 text-[11px] font-medium text-slate-600 dark:text-slate-300">
                    {channelLabel[selectedConversation.channel]}
                  </span>
                </div>
              </div>
              <div className="space-y-5 p-5">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Contact
                  </p>
                  <dl className="mt-3 space-y-3 text-sm">
                    <div>
                      <dt className="text-xs text-slate-400">Email</dt>
                      <dd className="mt-1 break-all">
                        {selectedCustomer.email ?? "Not provided"}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-slate-400">Phone</dt>
                      <dd className="mt-1">{selectedCustomer.phone ?? "Not provided"}</dd>
                    </div>
                  </dl>
                </div>
                <div className="border-t pt-4">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    Conversation
                  </p>
                  <dl className="mt-3 space-y-3 text-sm">
                    <div className="flex justify-between gap-2">
                      <dt className="text-slate-500">Status</dt>
                      <dd className="font-medium capitalize">{selectedConversation.status}</dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-slate-500">Unread</dt>
                      <dd className="font-medium">{selectedConversation.unread_count}</dd>
                    </div>
                  </dl>
                </div>
                <div className="border-t pt-4">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                      Customer tags
                    </p>
                    <select
                      aria-label="Add customer tag"
                      className="max-w-28 rounded-md border bg-background px-2 py-1 text-xs"
                      onChange={(event) => {
                        void assignTag(event.target.value);
                        event.target.value = "";
                      }}
                      value=""
                    >
                      <option value="">Add tag</option>
                      {tags
                        .filter(
                          (tag) =>
                            !customerTags.some((assigned) => assigned.id === tag.id),
                        )
                        .map((tag) => (
                          <option key={tag.id} value={tag.id}>
                            {tag.name}
                          </option>
                        ))}
                    </select>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {customerTags.length ? (
                      customerTags.map((tag) => (
                        <button
                          className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium"
                          key={tag.id}
                          onClick={() => void removeTag(tag.id)}
                          style={{
                            backgroundColor: `${tag.color}20`,
                            color: tag.color,
                          }}
                          title={`Remove ${tag.name}`}
                          type="button"
                        >
                          {tag.name}
                          <X size={12} />
                        </button>
                      ))
                    ) : (
                      <p className="text-xs text-slate-400">No tags assigned</p>
                    )}
                  </div>
                </div>
              </div>
            </>
          ) : (
            <p className="p-5 text-sm text-slate-400">Customer details appear here.</p>
          )}
        </aside>
      </div>
    </main>
  );
}
