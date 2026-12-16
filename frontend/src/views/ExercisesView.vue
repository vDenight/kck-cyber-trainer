<script setup lang="ts">
import { exercises } from '@/exercises'
</script>

<template>
  <section>
    <h2>Ćwiczenia</h2>
    <ul>
      <li v-for="exercise in exercises" :key="exercise.id">
        <RouterLink :to="{ name: 'workout', params: { exerciseId: exercise.id } }">
          {{ exercise.name }}
        </RouterLink>
      </li>
    </ul>
  </section>
</template>
