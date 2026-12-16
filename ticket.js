import { ref, computed, onMounted } from '../vendor/vue.esm-browser.prod.js';
import { request } from '../client/api.js';
import { formatDate, statuses } from '../client/format.js';
import StatusBadge from '../components/status-badge.js';
import CommentList from '../components/comment-list.js';

export default {
  components: { StatusBadge, CommentList },
  props: { user: { type: Object, required: true }, ticketId: { type: String, required: true } },
  setup(props) {
    const ticket = ref(null);
    const loading = ref(true);
    const error = ref('');
    const editing = ref(false);
    const title = ref('');
    const description = ref('');
    const saving = ref(false);
    const editError = ref('');
    const body = ref('');
    const commenting = ref(false);
    const commentError = ref('');
    const selectedStatus = ref('');
    const updatingStatus = ref(false);
    const statusError = ref('');
    const announcement = ref('');
    const canEdit = computed(() => ticket.value && props.user.role === 'requester' && props.user.id === ticket.value.owner_id);
    const isSupport = computed(() => props.user.role === 'support');
    async function load() {
      loading.value = true;
      error.value = '';
      try {
        ticket.value = await request('/tickets/' + props.ticketId);
        selectedStatus.value = ticket.value.status;
      } catch (failure) {
        error.value = failure.message;
      } finally {
        loading.value = false;
      }
    }
    function startEdit() {
      title.value = ticket.value.title;
      description.value = ticket.value.description;
      editError.value = '';
      editing.value = true;
    }
    async function save() {
      if (saving.value) return;
      saving.value = true;
      editError.value = '';
      try {
        const result = await request('/tickets/' + props.ticketId, { method: 'PATCH', body: { title: title.value, description: description.value } });
        ticket.value = { ...ticket.value, ...result };
        editing.value = false;
        announcement.value = 'Изменения сохранены.';
      } catch (failure) {
        editError.value = failure.message;
      } finally {
        saving.value = false;
      }
    }
    async function comment() {
      if (commenting.value) return;
      commenting.value = true;
      commentError.value = '';
      try {
        const result = await request('/tickets/' + props.ticketId + '/comments', { method: 'POST', body: { body: body.value } });
        ticket.value.comments.push(result);
        ticket.value.updated_at = result.created_at;
        body.value = '';
        announcement.value = 'Комментарий добавлен.';
      } catch (failure) {
        commentError.value = failure.message;
      } finally {
        commenting.value = false;
      }
    }
    async function changeStatus() {
      if (updatingStatus.value) return;
      updatingStatus.value = true;
      statusError.value = '';
      try {
        const result = await request('/tickets/' + props.ticketId + '/status', { method: 'PATCH', body: { status: selectedStatus.value } });
        ticket.value = { ...ticket.value, ...result };
        announcement.value = 'Статус обновлён.';
      } catch (failure) {
        statusError.value = failure.message;
      } finally {
        updatingStatus.value = false;
      }
    }
    onMounted(load);
    return { ticket, loading, error, editing, title, description, saving, editError, body, commenting, commentError, selectedStatus, updatingStatus, statusError, announcement, canEdit, isSupport, statuses, formatDate, load, startEdit, save, comment, changeStatus };
  },
  template: `
    <main class="workspace" id="main-content">
      <a class="back-link" href="#/tickets"><span aria-hidden="true">←</span> К списку заявок</a>
      <div v-if="loading" class="panel state-message" role="status"><span class="spinner" aria-hidden="true"></span>Загружаем заявку…</div>
      <section v-else-if="error" class="panel state-message"><h1 class="small-heading">Не удалось открыть заявку</h1><p class="notice error" role="alert">{{ error }}</p><button class="button secondary" type="button" @click="load">Повторить</button></section>
      <template v-else-if="ticket">
        <div class="sr-only" aria-live="polite">{{ announcement }}</div>
        <div class="ticket-layout">
          <div class="ticket-main">
            <section class="panel detail-panel" aria-labelledby="ticket-title">
              <div class="detail-topline"><div class="ticket-topline"><span class="ticket-number">Заявка № {{ ticket.id }}</span><StatusBadge :status="ticket.status" /></div><button v-if="canEdit && !editing" class="button text-button" type="button" @click="startEdit" data-testid="edit-ticket">Редактировать</button></div>
              <form v-if="editing" @submit.prevent="save" data-testid="ticket-edit-form" :aria-busy="saving">
                <h1 id="ticket-title" class="small-heading">Редактирование заявки</h1><div v-if="editError" class="notice error" role="alert">{{ editError }}</div>
                <div class="field"><label for="edit-title">Тема</label><input id="edit-title" name="title" v-model="title" required maxlength="160" :disabled="saving"></div>
                <div class="field"><label for="edit-description">Описание</label><textarea id="edit-description" name="description" v-model="description" required maxlength="5000" rows="7" :disabled="saving"></textarea></div>
                <div class="form-actions"><button type="submit" class="button primary" :disabled="saving">{{ saving ? 'Сохраняем…' : 'Сохранить изменения' }}</button><button type="button" class="button secondary" @click="editing = false" :disabled="saving">Отмена</button></div>
              </form>
              <template v-else><h1 id="ticket-title" class="ticket-title">{{ ticket.title }}</h1><h2 class="section-label">Описание</h2><p class="description text-block" data-testid="ticket-description">{{ ticket.description }}</p></template>
            </section>
            <section class="panel discussion-panel" aria-labelledby="discussion-title">
              <div class="section-heading"><h2 id="discussion-title">Обсуждение</h2><span class="count">{{ ticket.comments.length }}</span></div>
              <CommentList :comments="ticket.comments" />
              <form @submit.prevent="comment" class="comment-form" data-testid="comment-form" :aria-busy="commenting"><div v-if="commentError" class="notice error" role="alert">{{ commentError }}</div><div class="field"><label for="comment-body">Новый комментарий</label><textarea id="comment-body" name="body" v-model="body" required maxlength="3000" rows="4" :disabled="commenting"></textarea></div><button class="button primary" type="submit" :disabled="commenting">{{ commenting ? 'Отправляем…' : 'Отправить' }}</button></form>
            </section>
          </div>
          <aside class="ticket-aside">
            <section class="panel info-panel" aria-labelledby="info-title"><h2 id="info-title">О заявке</h2><dl><dt>Заявитель</dt><dd>{{ ticket.owner_name }}</dd><dt>Создана</dt><dd><time :datetime="ticket.created_at">{{ formatDate(ticket.created_at) }}</time></dd><dt>Обновлена</dt><dd><time :datetime="ticket.updated_at">{{ formatDate(ticket.updated_at) }}</time></dd></dl></section>
            <section v-if="isSupport" class="panel info-panel" aria-labelledby="status-title"><h2 id="status-title">Статус заявки</h2><form @submit.prevent="changeStatus" data-testid="status-form" :aria-busy="updatingStatus"><div v-if="statusError" class="notice error" role="alert">{{ statusError }}</div><div class="field"><label for="ticket-status" class="sr-only">Новый статус</label><select id="ticket-status" name="status" v-model="selectedStatus" :disabled="updatingStatus"><option v-for="item in statuses" :key="item.value" :value="item.value">{{ item.label }}</option></select></div><button class="button secondary full-width" type="submit" :disabled="updatingStatus || selectedStatus === ticket.status">{{ updatingStatus ? 'Обновляем…' : 'Обновить статус' }}</button></form></section>
          </aside>
        </div>
      </template>
    </main>
  `,
};
