import { ref, onMounted, computed } from '../vendor/vue.esm-browser.prod.js';
import { request } from '../client/api.js';
import { statuses, formatDate } from '../client/format.js';
import StatusBadge from '../components/status-badge.js';

export default {
  components: { StatusBadge },
  props: { user: { type: Object, required: true } },
  setup(props) {
    const tickets = ref([]);
    const q = ref('');
    const status = ref('');
    const loading = ref(true);
    const error = ref('');
    const creating = ref(false);
    const createError = ref('');
    const showCreate = ref(false);
    const title = ref('');
    const description = ref('');
    let loadId = 0;
    const isRequester = computed(() => props.user.role === 'requester');
    async function load() {
      const current = ++loadId;
      loading.value = true;
      error.value = '';
      const params = new URLSearchParams();
      if (q.value) params.set('q', q.value);
      if (status.value) params.set('status', status.value);
      try {
        const result = await request('/tickets' + (params.size ? '?' + params.toString() : ''));
        if (current === loadId) tickets.value = result;
      } catch (failure) {
        if (current === loadId) error.value = failure.message;
      } finally {
        if (current === loadId) loading.value = false;
      }
    }
    async function create() {
      if (creating.value) return;
      creating.value = true;
      createError.value = '';
      try {
        const ticket = await request('/tickets', { method: 'POST', body: { title: title.value, description: description.value } });
        location.hash = '#/tickets/' + ticket.id;
      } catch (failure) {
        createError.value = failure.message;
      } finally {
        creating.value = false;
      }
    }
    function cancelCreate() { showCreate.value = false; createError.value = ''; }
    function resetFilters() { q.value = ''; status.value = ''; load(); }
    onMounted(load);
    return { tickets, q, status, statuses, formatDate, loading, error, creating, createError, showCreate, title, description, isRequester, load, create, cancelCreate, resetFilters };
  },
  template: `
    <main class="workspace" id="main-content">
      <div class="page-heading"><h1>{{ isRequester ? 'Мои заявки' : 'Очередь заявок' }}</h1><button v-if="isRequester && !showCreate" class="button primary" type="button" data-testid="new-ticket" @click="showCreate = true">Новая заявка <span aria-hidden="true">＋</span></button></div>
      <section v-if="showCreate && isRequester" class="panel create-panel" aria-labelledby="create-title">
        <h2 id="create-title">Новая заявка</h2>
        <form @submit.prevent="create" data-testid="ticket-create-form" :aria-busy="creating">
          <div v-if="createError" class="notice error" role="alert">{{ createError }}</div>
          <div class="field"><label for="new-title">Тема</label><input id="new-title" name="title" v-model="title" required maxlength="160" :disabled="creating"></div>
          <div class="field"><label for="new-description">Описание</label><textarea id="new-description" name="description" v-model="description" required maxlength="5000" rows="5" :disabled="creating"></textarea></div>
          <div class="form-actions"><button class="button primary" type="submit" :disabled="creating">{{ creating ? 'Создаём…' : 'Создать заявку' }}</button><button class="button secondary" type="button" @click="cancelCreate" :disabled="creating">Отмена</button></div>
        </form>
      </section>
      <section class="panel queue-panel" aria-label="Список заявок">
        <form class="filter-bar" @submit.prevent="load" data-testid="ticket-search-form">
          <div class="search-field"><label class="sr-only" for="search">Поиск по теме и описанию</label><input id="search" name="q" type="search" v-model="q" placeholder="Поиск по теме и описанию"><button class="button secondary" type="submit">Найти</button></div>
          <div class="filter-field"><label class="sr-only" for="status-filter">Статус заявки</label><select id="status-filter" name="status" v-model="status" @change="load"><option value="">Все статусы</option><option v-for="item in statuses" :key="item.value" :value="item.value">{{ item.label }}</option></select></div>
        </form>
        <div v-if="loading" class="state-message" role="status"><span class="spinner" aria-hidden="true"></span>Загружаем заявки…</div>
        <div v-else-if="error" class="state-message"><p class="notice error" role="alert">{{ error }}</p><button class="button secondary" @click="load" type="button">Повторить</button></div>
        <template v-else-if="tickets.length">
          <div class="list-caption"><span>Заявки · {{ tickets.length }}</span></div>
          <ul class="ticket-list">
            <li v-for="ticket in tickets" :key="ticket.id"><a :href="'#/tickets/' + ticket.id" class="ticket-row" data-testid="ticket-row"><div class="ticket-summary"><div class="ticket-topline"><span class="ticket-number">№ {{ ticket.id }}</span><StatusBadge :status="ticket.status" /></div><h2>{{ ticket.title }}</h2><p>{{ ticket.description }}</p><div class="ticket-meta"><span>{{ ticket.owner_name }}</span><span aria-hidden="true">·</span><time :datetime="ticket.created_at">{{ formatDate(ticket.created_at) }}</time></div></div><span class="row-arrow" aria-hidden="true">→</span></a></li>
          </ul>
        </template>
        <div v-else class="state-message empty-state"><div class="empty-symbol" aria-hidden="true">≡</div><h2>{{ q || status ? 'Ничего не найдено' : 'Заявок пока нет' }}</h2><p class="muted">{{ q || status ? 'Попробуйте другой запрос или измените статус.' : isRequester ? 'Создайте заявку, чтобы обратиться в поддержку.' : 'Новые обращения появятся здесь.' }}</p><button v-if="q || status" class="button secondary" type="button" @click="resetFilters">Сбросить фильтры</button><button v-else-if="isRequester && !showCreate" class="button primary" type="button" @click="showCreate = true">Создать заявку</button></div>
      </section>
    </main>
  `,
};
