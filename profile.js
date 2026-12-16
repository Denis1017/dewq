import { ref } from '../vendor/vue.esm-browser.prod.js';
import { request } from '../client/api.js';
import { initials } from '../client/format.js';

export default {
  props: { user: { type: Object, required: true } },
  emits: ['updated'],
  setup(props, { emit }) {
    const displayName = ref(props.user.display_name);
    const busy = ref(false);
    const error = ref('');
    const success = ref('');
    async function save() {
      if (busy.value) return;
      busy.value = true;
      error.value = '';
      success.value = '';
      try {
        const result = await request('/me', { method: 'PATCH', body: { display_name: displayName.value } });
        emit('updated', result);
        displayName.value = (result.user || result).display_name;
        success.value = 'Имя сохранено.';
      } catch (failure) {
        error.value = failure.message;
      } finally {
        busy.value = false;
      }
    }
    return { displayName, busy, error, success, save, initials };
  },
  template: `
    <main class="workspace profile-page" id="main-content"><div class="page-heading"><h1>Профиль</h1></div>
      <section class="panel profile-panel" aria-labelledby="profile-title"><div class="profile-summary"><div class="avatar avatar-large" aria-hidden="true">{{ initials(user.display_name) }}</div><div><h2 id="profile-title">{{ user.display_name }}</h2><p class="muted">{{ user.role === 'support' ? 'Сотрудник поддержки' : 'Заявитель' }}</p></div></div><dl class="account-details"><div><dt>Логин</dt><dd>{{ user.login }}</dd></div><div><dt>Номер пользователя</dt><dd>{{ user.id }}</dd></div></dl><form @submit.prevent="save" data-testid="profile-form" :aria-busy="busy"><div v-if="error" class="notice error" role="alert">{{ error }}</div><div v-if="success" class="notice success" role="status">{{ success }}</div><div class="field"><label for="display-name">Отображаемое имя</label><input id="display-name" name="display_name" v-model="displayName" required maxlength="80" autocomplete="name" :disabled="busy"></div><button class="button primary" type="submit" :disabled="busy">{{ busy ? 'Сохраняем…' : 'Сохранить имя' }}</button></form></section>
    </main>
  `,
};
