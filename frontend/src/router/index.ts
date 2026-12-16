import { createRouter, createWebHistory } from 'vue-router'

import ExercisesView from '@/views/ExercisesView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'exercises', component: ExercisesView },
    {
      path: '/workout/:exerciseId',
      name: 'workout',
      component: () => import('@/views/WorkoutView.vue'),
      props: true,
    },
  ],
})

export default router
