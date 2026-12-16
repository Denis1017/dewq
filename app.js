import { createApp, ref, computed, onMounted, onUnmounted, watch, nextTick } from './vendor/vue.esm-browser.prod.js';
import { request, setSessionToken } from './client/api.js';
import { initials } from './client/format.js';
import Login from './screens/login.js';
import Queue from './screens/queue.js';
import Ticket from './screens/ticket.js';
import Profile from './screens/profile.js';

createApp({
  components: { Login, Queue, Ticket, Profile },
  setup() {
    const user = ref(null);
    const loading = ref(true);
    const startupError = ref('');
    const sessionMessage = ref('');
    const logoutError = ref('');
    const loggingOut = ref(false);
    const hash = ref(location.hash);
    const route = computed(() => {
      if (hash.value === '#/profile') return { name: 'profile' };
      const match = hash.value.match(/^#\/tickets\/([1-9][0-9]*)$/);
      return match ? { name: 'ticket', id: match[1] } : { name: 'queue' };
    });
    function setSession(result) {
      user.value = result.user || result;
      if (result.csrf_token) setSessionToken(result.csrf_token);
      sessionMessage.value = '';
    }
    async function loadSession() {
      loading.value = true;
      startupError.value = '';
      try {
        setSession(await request('/me'));
      } catch (failure) {
        if (failure.status !== 401) startupError.value = failure.message;
      } finally {
        loading.value = false;
      }
    }
    async function logout() {
      if (loggingOut.value) return;
      loggingOut.value = true;
      logoutError.value = '';
      try {
        await request('/session', { method: 'DELETE' });
        user.value = null;
        setSessionToken('');
        location.hash = '#/tickets';
      } catch (failure) {
        logoutError.value = failure.message;
      } finally {
        loggingOut.value = false;
      }
    }
    function hashChanged() { hash.value = location.hash; }
    function skipToContent() {
      const main = document.getElementById('main-content');
      main?.setAttribute('tabindex', '-1');
      main?.focus();
    }
    function sessionExpired() {
      user.value = null;
      setSessionToken('');
      sessionMessage.value = 'Сессия завершена. Войдите, чтобы продолжить.';
    }
    watch([route, user], async () => {
      document.title = (route.value.name === 'profile' ? 'Профиль' : route.value.name === 'ticket' ? 'Заявка № ' + route.value.id : 'Заявки') + ' — Служба поддержки';
      await nextTick();
      if (user.value) {
        const heading = document.querySelector('main h1');
        heading?.setAttribute('tabindex', '-1');
        heading?.focus({ preventScroll: true });
      }
      window.scrollTo(0, 0);
    });
    onMounted(() => {
      window.addEventListener('hashchange', hashChanged);
      window.addEventListener('session-expired', sessionExpired);
      loadSession();
    });
    onUnmounted(() => {
      window.removeEventListener('hashchange', hashChanged);
      window.removeEventListener('session-expired', sessionExpired);
    });
    return { user, loading, startupError, sessionMessage, logoutError, loggingOut, route, initials, setSession, loadSession, logout, skipToContent };
  },
  template: `
    <a v-if="user" class="skip-link" href="#main-content" @click.prevent="skipToContent">К содержимому</a>
    <header v-if="user" class="site-header"><div class="header-inner"><a href="#/tickets" class="brand" aria-label="Служба поддержки — список заявок"><span class="brand-mark" aria-hidden="true">П</span><span>Служба поддержки</span></a><nav class="main-nav" aria-label="Главная навигация"><a href="#/tickets" :class="{ active: route.name !== 'profile' }" :aria-current="route.name !== 'profile' ? 'page' : undefined">Заявки</a><a href="#/profile" :class="{ active: route.name === 'profile' }" :aria-current="route.name === 'profile' ? 'page' : undefined">Профиль</a></nav><div class="account-nav"><a class="account-link" href="#/profile"><span class="avatar avatar-small" aria-hidden="true">{{ initials(user.display_name) }}</span><span class="account-name">{{ user.display_name }}</span></a><button class="logout-button" type="button" @click="logout" :disabled="loggingOut">{{ loggingOut ? 'Выходим…' : 'Выйти' }}</button></div></div></header>
    <div v-if="loading" class="boot-state" role="status"><span class="spinner" aria-hidden="true"></span>Загружаем службу поддержки…</div>
    <main v-else-if="startupError" class="workspace"><section class="panel state-message"><h1 class="small-heading">Сервис пока недоступен</h1><p class="notice error" role="alert">{{ startupError }}</p><button class="button primary" type="button" @click="loadSession">Повторить</button></section></main>
    <template v-else-if="!user"><p v-if="sessionMessage" class="session-notice notice" role="status">{{ sessionMessage }}</p><Login @signed-in="setSession" /></template>
    <template v-else><p v-if="logoutError" class="workspace notice error" role="alert">{{ logoutError }}</p><Profile v-if="route.name === 'profile'" :user="user" @updated="setSession" /><Ticket v-else-if="route.name === 'ticket'" :key="route.id" :user="user" :ticket-id="route.id" /><Queue v-else :user="user" /></template>

  `,
}).mount('#app');
