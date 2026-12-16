import { statusLabel } from '../client/format.js';

export default {
  props: { status: { type: String, required: true } },
  setup() { return { statusLabel }; },
  template: `<span class="status-badge" :class="'status-' + status"><span class="status-dot" aria-hidden="true"></span>{{ statusLabel(status) }}</span>`,
};
