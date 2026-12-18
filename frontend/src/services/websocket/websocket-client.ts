export class WebSocketClient {
  constructor(private url: string) {}

  connect(): WebSocket {
    return new WebSocket(this.url);
  }
}
