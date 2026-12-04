import { websocketUrl } from "@/lib/api";
import { isRealtimeEvent, type RealtimeEvent } from "@/types/api";

export function connectAdminSocket(
  onEvent: (event: RealtimeEvent) => void,
  onError: () => void,
): WebSocket {
  const socket = new WebSocket(websocketUrl());
  socket.addEventListener("message", (message: MessageEvent<string>) => {
    try {
      const event: unknown = JSON.parse(message.data);
      if (isRealtimeEvent(event)) onEvent(event);
    } catch {
      onError();
    }
  });
  socket.addEventListener("error", onError);
  return socket;
}

export function sendTyping(
  socket: WebSocket | null,
  conversationId: string,
  isTyping: boolean,
): void {
  if (socket?.readyState !== WebSocket.OPEN) return;
  socket.send(
    JSON.stringify({
      event: "typing",
      conversation_id: conversationId,
      is_typing: isTyping,
    }),
  );
}