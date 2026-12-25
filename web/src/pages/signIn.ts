import { api, ApiFailure } from '../api';
import { h } from '../dom';
import { errorText, tooManyAttemptsText } from '../texts';

export function signInPage(onSignedIn: () => void): HTMLElement {
  const password = h('input', {
    id: 'password',
    type: 'password',
    autocomplete: 'current-password',
    'aria-describedby': 'password-error',
  });
  const error = h('p', { id: 'password-error', role: 'alert', class: 'error' });
  const button = h('button', { type: 'submit', class: 'primary' }, 'Sign in');

  function showError(text: string): void {
    error.textContent = text;
    password.toggleAttribute('aria-invalid', text !== '');
    password.focus();
  }

  async function submit(event: Event): Promise<void> {
    event.preventDefault();
    if (button.disabled) return;
    if (password.value === '') {
      showError('Enter the password.');
      return;
    }
    button.disabled = true;
    try {
      await api.signIn(password.value);
      onSignedIn();
    } catch (failure) {
      const { code, fields } = failure as ApiFailure;
      const retryAfter = fields.retry_after;
      // After a lost connection the user can send the same password again.
      if (code !== 'no_answer') password.value = '';
      showError(
        typeof retryAfter === 'number'
          ? tooManyAttemptsText(retryAfter, Date.now())
          : errorText(code),
      );
    } finally {
      button.disabled = false;
    }
  }

  // `novalidate`: the browser's own message would be in the browser's language.
  const form = h(
    'form',
    { novalidate: true, onsubmit: (event) => void submit(event) },
    h('h1', {}, 'Sign in'),
    h('div', { class: 'field' }, h('label', { for: 'password' }, 'Password'), password, error),
    button,
    h(
      'p',
      { class: 'secondary' },
      'This device stays signed in as long as you use it at least once every 30 days.',
    ),
  );
  return h(
    'div',
    { class: 'sign-in' },
    h('main', {}, h('header', { class: 'product' }, 'Clio Docs'), form),
    h(
      'p',
      { class: 'statement' },
      'The agent ',
      h('del', {}, 'changes the text.'),
      ' ',
      h('ins', {}, 'proposes an edit.'),
      ' You decide.',
    ),
  );
}
