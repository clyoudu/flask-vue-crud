import { createRouter, createWebHistory } from 'vue-router'
import Books from '../components/Books.vue'
import BookCopies from '../components/BookCopies.vue'
import Flows from '../components/Flows.vue'
import Ping from '../components/Ping.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      name: 'Books',
      component: Books,
    },
    {
      path: '/books/:id',
      name: 'BookCopies',
      component: BookCopies,
      props: true,
    },
    {
      path: '/flows',
      name: 'Flows',
      component: Flows,
    },
    {
      path: '/ping',
      name: 'ping',
      component: Ping
    },
  ]
})

export default router
