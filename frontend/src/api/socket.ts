import type { ClientMessage, ServerMessage } from './messages'

export type ConnectionStatus = 'connecting' | 'open' | 'closed'

export interface SessionSocket {
  send(message: ClientMessage): void
  close(): void
}

interface SessionSocketHandlers {
  onMessage(message: ServerMessage): void
  onStatusChange(status: ConnectionStatus): void
}

const RECONNECT_DELAY_MS = 2000

export function sessionSocketUrl(location: Location = window.location): string {
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${location.host}/api/ws`
}

export function openSessionSocket(url: string, handlers: SessionSocketHandlers): SessionSocket {
  let socket: WebSocket | null = null
  let reconnectTimer: ReturnType<typeof setTimeout> | undefined
  let closedByUser = false

  function connect() {
    handlers.onStatusChange('connecting')
    socket = new WebSocket(url)
    socket.onopen = () => handlers.onStatusChange('open')
    socket.onmessage = (event) => handlers.onMessage(JSON.parse(event.data) as ServerMessage)
    socket.onclose = () => {
      handlers.onStatusChange('closed')
      if (!closedByUser) {
        reconnectTimer = setTimeout(connect, RECONNECT_DELAY_MS)
      }
    }
  }

  connect()

  return {
    send(message) {
      if (socket?.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify(message))
      }
    },
    close() {
      closedByUser = true
      clearTimeout(reconnectTimer)
      socket?.close()
    },
  }
}
