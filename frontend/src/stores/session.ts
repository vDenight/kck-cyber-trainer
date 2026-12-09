import { ref } from 'vue'
import { defineStore } from 'pinia'

import type { FaultCode, ServerMessage, SetState } from '@/api/messages'
import {
  openSessionSocket,
  sessionSocketUrl,
  type ConnectionStatus,
  type SessionSocket,
} from '@/api/socket'

export interface SetSummary {
  reps: number
  faults: Partial<Record<FaultCode, number>>
}

export const useSessionStore = defineStore('session', () => {
  const connection = ref<ConnectionStatus>('closed')
  const exerciseId = ref<string | null>(null)
  const setState = ref<SetState>('idle')
  const reps = ref(0)
  const lastFault = ref<FaultCode | null>(null)
  const summary = ref<SetSummary | null>(null)

  let socket: SessionSocket | null = null

  function connect(open: typeof openSessionSocket = openSessionSocket) {
    socket?.close()
    socket = open(sessionSocketUrl(), {
      onMessage: handleMessage,
      onStatusChange: (status) => {
        connection.value = status
      },
    })
  }

  function disconnect() {
    socket?.close()
    socket = null
    connection.value = 'closed'
  }

  function selectExercise(id: string) {
    exerciseId.value = id
  }

  function startSet() {
    if (exerciseId.value) {
      socket?.send({ type: 'set.start', exercise_id: exerciseId.value })
    }
  }

  function stopSet() {
    socket?.send({ type: 'set.stop' })
  }

  function cancelSet() {
    socket?.send({ type: 'set.cancel' })
  }

  function handleMessage(message: ServerMessage) {
    switch (message.type) {
      case 'set.state':
        setState.value = message.state
        if (message.state === 'active') {
          reps.value = 0
          lastFault.value = null
          summary.value = null
        }
        break
      case 'rep':
        reps.value = message.count
        break
      case 'fault':
        lastFault.value = message.code
        break
      case 'set.summary':
        summary.value = { reps: message.reps, faults: message.faults }
        break
    }
  }

  return {
    connection,
    exerciseId,
    setState,
    reps,
    lastFault,
    summary,
    connect,
    disconnect,
    selectExercise,
    startSet,
    stopSet,
    cancelSet,
  }
})
