// Аватар людини: фото, якщо воно є, інакше перша літера імені.
import { h } from '../core/dom.js';
import { initials } from '../core/format.js';

/** person: { id, name, has_avatar }. size: '' | 'sm' | 'lg' | 'xl'. */
export function avatar(person, size = '') {
  const className = `avatar${size ? ` avatar-${size}` : ''}`;
  if (person.has_avatar) {
    return h('span', { class: className },
      h('img', { src: `/api/users/${person.id}/avatar`, alt: '', width: 128, height: 128, loading: 'lazy' }));
  }
  return h('span', { class: className, 'aria-hidden': 'true' }, initials(person.name));
}
