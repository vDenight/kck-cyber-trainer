import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import type { ServerMessage } from '@/api/messages'
import type { ConnectionStatus, SessionSocket } from '@/api/socket'
import { useSessionStore } from '../session'

function connectFakeSocket(store: ReturnType<typeof useSessionStore>) {
  const send = vi.fn<SessionSocket['send']>()
  let onMessage: (message: ServerMessage) => void = () => {}
  let onStatusChange: (status: ConnectionStatus) => void = () => {}

  store.connect((_url, handlers) => {
    onMessage = handlers.onMessage
    onStatusChange = handlers.onStatusChange
    return { send, close: vi.fn<SessionSocket['close']>() }
  })

  return {
    send,
    receive: (message: ServerMessage) => onMessage(message),
    setStatus: (status: ConnectionStatus) => onStatusChange(status),
  }
}

describe('session store', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('sends a start intent for the selected exercise', () => {
    const store = useSessionStore()
    const socket = connectFakeSocket(store)

    store.selectExercise('hammer-curl')
    store.startSet()

    expect(socket.send).toHaveBeenCalledWith({ type: 'set.start', exercise_id: 'hammer-curl' })
  })

  it('sends stop and cancel intents', () => {
    const store = useSessionStore()
    const socket = connectFakeSocket(store)

    store.stopSet()
    store.cancelSet()

    expect(socket.send).toHaveBeenNthCalledWith(1, { type: 'set.stop' })
    expect(socket.send).toHaveBeenNthCalledWith(2, { type: 'set.cancel' })
  })

  it('does not start a set without a selected exercise', () => {
    const store = useSessionStore()
    const socket = connectFakeSocket(store)

    store.startSet()

    expect(socket.send).not.toHaveBeenCalled()
  })

  it('tracks connection status reported by the socket', () => {
    const store = useSessionStore()
    const socket = connectFakeSocket(store)

    socket.setStatus('open')

    expect(store.connection).toBe('open')
  })

  it('follows set state, reps and faults reported by the backend', () => {
    const store = useSessionStore()
    const socket = connectFakeSocket(store)

    socket.receive({ type: 'set.state', state: 'active' })
    socket.receive({ type: 'rep', count: 3 })
    socket.receive({ type: 'fault', code: 'B2' })
    socket.receive({ type: 'set.state', state: 'idle' })
    socket.receive({ type: 'set.summary', reps: 3, faults: { B2: 1 } })

    expect(store.setState).toBe('idle')
    expect(store.reps).toBe(3)
    expect(store.lastFault).toBe('B2')
    expect(store.summary).toEqual({ reps: 3, faults: { B2: 1 } })
  })

  it('resets counters when a new set starts', () => {
    const store = useSessionStore()
    const socket = connectFakeSocket(store)

    socket.receive({ type: 'rep', count: 5 })
    socket.receive({ type: 'fault', code: 'B1' })
    socket.receive({ type: 'set.state', state: 'active' })

    expect(store.reps).toBe(0)
    expect(store.lastFault).toBeNull()
    expect(store.summary).toBeNull()
  })
})
