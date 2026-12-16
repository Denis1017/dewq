let csrfToken = '';
let sessionVersion = 0;

export function setSessionToken(token) {
  csrfToken = token || '';
  sessionVersion += 1;
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export async function request(path, options = {}) {
  const requestSessionVersion = sessionVersion;
  const method = options.method || 'GET';
  const headers = { Accept: 'application/json' };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (csrfToken && method !== 'GET') headers['X-CSRF-Token'] = csrfToken;
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      credentials: 'same-origin',
      ...(options.body !== undefined ? { body: JSON.stringify(options.body) } : {}),
    });
  } catch {
    throw new ApiError('Не удалось связаться с сервером. Проверьте подключение и повторите попытку.', 0);
  }
  if (response.status === 204) return null;
  let data;
  try {
    data = await response.json();
  } catch {
    throw new ApiError('Сервер вернул неожиданный ответ. Попробуйте ещё раз.', response.status);
  }
  if (!response.ok) {
    const messages = {
      401: 'Сессия завершена. Войдите снова.',
      403: 'Недостаточно прав для этого действия.',
      404: 'Заявка не найдена или недоступна.',
      422: 'Проверьте заполненные поля и повторите попытку.',
      429: 'Слишком много запросов. Попробуйте немного позже.',
    };
    if (response.status === 401 && requestSessionVersion === sessionVersion && path !== '/session' && !(path === '/me' && method === 'GET')) {
      window.dispatchEvent(new Event('session-expired'));
    }
    throw new ApiError(messages[response.status] || 'Не удалось выполнить действие. Попробуйте ещё раз.', response.status);
  }
  return data;
}
