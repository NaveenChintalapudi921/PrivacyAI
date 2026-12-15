import { useSyncExternalStore } from 'react';

const eventName = 'privacyshield:organization';

export function setActiveOrganization(id: string) {
  if (id) localStorage.setItem('organizationId', id);
  else localStorage.removeItem('organizationId');
  window.dispatchEvent(new Event(eventName));
}

export function useActiveOrganization() {
  return useSyncExternalStore(
    (notify) => {
      window.addEventListener(eventName, notify);
      window.addEventListener('storage', notify);
      return () => {
        window.removeEventListener(eventName, notify);
        window.removeEventListener('storage', notify);
      };
    },
    () => localStorage.getItem('organizationId') || '',
  );
}
