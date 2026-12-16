import { ref, nextTick } from '../vendor/vue.esm-browser.prod.js';
import { request } from '../client/api.js';

export default {
  emits: ['signed-in'],
  setup(props, { emit }) {
    const login = ref('');
    const password = ref('');
    const busy = ref(false);
    const error = ref('');
    const loginInput = ref(null);
    async function signIn() {
      if (busy.value) return;
      busy.value = true;
      error.value = '';
      try {
        const session = await request('/session', { method: 'POST', body: { login: login.value, password: password.value } });
        password.value = '';
        emit('signed-in', session);
      } catch (failure) {
        error.value = failure.status === 401 ? 'Неверный логин или пароль.' : failure.message;
      } finally {
        busy.value = false;
      }
    }
    nextTick(() => loginInput.value?.focus());
    return { login, password, busy, error, loginInput, signIn };
  },
  template: `
    <main class="login-page" id="main-content">
      <h1 class="login-heading">Служба поддержки</h1>
      <section class="panel login-panel" aria-labelledby="login-title">
        <h2 id="login-title">Вход</h2>
        <form @submit.prevent="signIn" data-testid="login-form" :aria-busy="busy">
          <div v-if="error" class="notice error" role="alert">{{ error }}</div>
          <div class="field"><label for="login">Логин</label><input id="login" name="login" ref="loginInput" v-model="login" autocomplete="username" required :disabled="busy"></div>
          <div class="field"><label for="password">Пароль</label><input id="password" name="password" type="password" v-model="password" autocomplete="current-password" required :disabled="busy"></div>
          <button class="button primary full-width" type="submit" :disabled="busy">{{ busy ? 'Входим…' : 'Войти' }}</button>
        </form>
      </section>
    </main>
  `,
};
