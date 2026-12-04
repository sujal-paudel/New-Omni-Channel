"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { LoaderCircle, MessageCircle, Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ApiError, api, liveChatWebsocketUrl } from "@/lib/api";
import {
  isRealtimeEvent,
  type LiveChatSession,
  type Message,
} from "@/types/api";

export function LiveChatWidget() {
  const [session, setSession] = useState<LiveChatSession | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [agentTyping, setAgentTyping] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);
  const lastTypingSentAtRef = useRef(0);
  const typingTimerRef = useRef<number | null>(null);

  useEffect(
    () => () => {
      socketRef.current?.close();
      if (typingTimerRef.current !== null) {
        window.clearTimeout(typingTimerRef.current);
      }
    },
    [],
  );

  async function beginChat(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const newSession = await api.createLiveChatSession({
        name: name.trim(),
        email: email.trim(),
        ...(phone.trim() ? { phone: phone.trim() } : {}),
      });
      setSession(newSession);
      const socket = new WebSocket(
        liveChatWebsocketUrl(
          newSession.conversation.id,
          newSession.visitor_token,
        ),
      );
      socketRef.current = socket;
      socket.addEventListener("message", (incoming: MessageEvent<string>) => {
        try {
          const event: unknown = JSON.parse(incoming.data);
          if (
            isRealtimeEvent(event) &&
            event.event === "new_message" &&
            event.message
          ) {
            const incomingMessage = event.message;
            setMessages((current) =>
              current.some((message) => message.id === incomingMessage.id)
                ? current
                : [...current, incomingMessage],
            );
          } else if (
            isRealtimeEvent(event) &&
            event.event === "typing" &&
            event.user_id
          ) {
            setAgentTyping(event.is_typing === true);
            if (typingTimerRef.current !== null) {
              window.clearTimeout(typingTimerRef.current);
            }
            if (event.is_typing) {
              typingTimerRef.current = window.setTimeout(
                () => setAgentTyping(false),
                2500,
              );
            }
          }
        } catch {
          setError("Received an unreadable message from the server.");
        }
      });
      socket.addEventListener("error", () => {
        setError("Live chat connection failed. Check your connection and retry.");
      });
    } catch (reason) {
      setError(
        reason instanceof ApiError
          ? reason.message
          : "Unable to start a chat right now.",
      );
    } finally {
      setBusy(false);
    }
  }

  function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const socket = socketRef.current;
    if (!draft.trim() || socket?.readyState !== WebSocket.OPEN) {
      setError("The chat is connecting. Please try again in a moment.");
      return;
    }
    socket.send(JSON.stringify({ event: "message", content: draft.trim() }));
    socket.send(JSON.stringify({ event: "typing", is_typing: false }));
    setDraft("");
  }

  function updateDraft(value: string) {
    setDraft(value);
    const socket = socketRef.current;
    if (socket?.readyState === WebSocket.OPEN) {
      const typing = value.length > 0;
      if (!typing || Date.now() - lastTypingSentAtRef.current > 1200) {
        socket.send(JSON.stringify({ event: "typing", is_typing: typing }));
        lastTypingSentAtRef.current = Date.now();
      }
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-100 p-4 dark:bg-slate-950">
      <section className="flex h-[min(760px,92vh)] w-full max-w-md flex-col overflow-hidden rounded-3xl border bg-card shadow-panel">
        <header className="flex items-center gap-3 bg-blue-600 px-5 py-4 text-white">
          <div className="grid h-10 w-10 place-items-center rounded-xl bg-white/15">
            <MessageCircle size={20} />
          </div>
          <div>
            <h1 className="font-semibold">Customer support</h1>
            <p className="text-xs text-blue-100">We’re here to help</p>
          </div>
        </header>

        {!session ? (
          <form className="space-y-4 p-6" onSubmit={beginChat}>
            <div>
              <h2 className="text-lg font-semibold">Start a conversation</h2>
              <p className="mt-1 text-sm text-slate-500">
                Share your details and our team will be with you shortly.
              </p>
            </div>
            <label className="block space-y-1.5 text-sm font-medium">
              Name
              <input
                autoComplete="name"
                className="h-10 w-full rounded-lg border bg-background px-3 font-normal outline-none focus:ring-2 focus:ring-blue-500"
                onChange={(event) => setName(event.target.value)}
                required
                value={name}
              />
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              Email
              <input
                autoComplete="email"
                className="h-10 w-full rounded-lg border bg-background px-3 font-normal outline-none focus:ring-2 focus:ring-blue-500"
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
            </label>
            <label className="block space-y-1.5 text-sm font-medium">
              Phone <span className="font-normal text-slate-400">optional</span>
              <input
                autoComplete="tel"
                className="h-10 w-full rounded-lg border bg-background px-3 font-normal outline-none focus:ring-2 focus:ring-blue-500"
                onChange={(event) => setPhone(event.target.value)}
                type="tel"
                value={phone}
              />
            </label>
            {error && (
              <p className="text-sm text-red-600" role="alert">
                {error}
              </p>
            )}
            <Button className="w-full" disabled={busy} type="submit">
              {busy && <LoaderCircle className="animate-spin" size={16} />}
              Start chat
            </Button>
          </form>
        ) : (
          <>
            <div className="flex-1 space-y-3 overflow-y-auto p-4">
              <div className="mx-auto my-2 max-w-[85%] rounded-2xl bg-muted px-4 py-3 text-center text-xs leading-5 text-slate-500">
                You’re chatting with the support team. Messages are connected in
                real time.
              </div>
              {agentTyping && (
                <p className="text-xs text-slate-500">Support is typing...</p>
              )}
              {messages.map((message) => (
                <div
                  className={`flex ${message.direction === "inbound" ? "justify-end" : "justify-start"}`}
                  key={message.id}
                >
                  <p
                    className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-5 ${
                      message.direction === "inbound"
                        ? "rounded-br-md bg-blue-600 text-white"
                        : "rounded-bl-md border bg-background"
                    }`}
                  >
                    {message.content ?? "Attachment"}
                  </p>
                </div>
              ))}
            </div>
            {error && (
              <p className="px-4 pb-2 text-xs text-red-600" role="alert">
                {error}
              </p>
            )}
            <form className="border-t p-3" onSubmit={sendMessage}>
              <div className="flex items-center gap-2">
                <input
                  className="h-11 min-w-0 flex-1 rounded-xl border bg-background px-3 text-sm outline-none focus:ring-2 focus:ring-blue-500"
                  onChange={(event) => updateDraft(event.target.value)}
                  placeholder="Type a message..."
                  value={draft}
                />
                <Button aria-label="Send message" size="icon" type="submit">
                  <Send size={17} />
                </Button>
              </div>
            </form>
          </>
        )}
      </section>
    </main>
  );
}
