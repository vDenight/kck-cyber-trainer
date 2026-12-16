<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'

import { useSessionStore } from '@/stores/session'

const props = defineProps<{ exerciseId: string }>()

const session = useSessionStore()
const { connection, setState, reps, lastFault, summary } = storeToRefs(session)

const connectionLabels = {
  connecting: 'Łączenie z backendem…',
  open: 'Połączono',
  closed: 'Brak połączenia',
} as const

const setStateLabels = {
  idle: 'Oczekiwanie',
  active: 'Seria w toku',
} as const

onMounted(() => {
  session.selectExercise(props.exerciseId)
  session.connect()
})

onUnmounted(() => session.disconnect())
</script>

<template>
  <section>
    <p>{{ connectionLabels[connection] }}</p>
    <p>{{ setStateLabels[setState] }} · powtórzenia: {{ reps }}</p>
    <p v-if="lastFault">Ostatni błąd: {{ lastFault }}</p>

    <div>
      <button type="button" :disabled="connection !== 'open'" @click="session.startSet()">
        Start
      </button>
      <button type="button" :disabled="connection !== 'open'" @click="session.stopSet()">
        Stop
      </button>
      <button type="button" :disabled="connection !== 'open'" @click="session.cancelSet()">
        Anuluj
      </button>
    </div>

    <dl v-if="summary">
      <dt>Powtórzenia</dt>
      <dd>{{ summary.reps }}</dd>
      <template v-for="(count, code) in summary.faults" :key="code">
        <dt>{{ code }}</dt>
        <dd>{{ count }}</dd>
      </template>
    </dl>
  </section>
</template>
