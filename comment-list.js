import { formatDate, initials } from '../client/format.js';

export default {
  props: { comments: { type: Array, required: true } },
  setup() { return { formatDate, initials }; },
  template: `
    <ol v-if="comments.length" class="comment-list" aria-label="Комментарии">
      <li v-for="comment in comments" :key="comment.id" class="comment" data-testid="comment">
        <div class="avatar" aria-hidden="true">{{ initials(comment.author_name) }}</div>
        <div class="comment-content">
          <div class="comment-meta"><strong>{{ comment.author_name }}</strong><time :datetime="comment.created_at">{{ formatDate(comment.created_at) }}</time></div>
          <div class="comment-body text-block" data-testid="comment-body"
               v-text="comment.body"></div>
        </div>
      </li>
    </ol>
    <div v-else class="empty-comments"><p>Комментариев пока нет</p></div>
  `,
};
