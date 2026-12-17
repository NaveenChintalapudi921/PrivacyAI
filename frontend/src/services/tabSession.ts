const TAB_ID_KEY = 'privacyshield:tab_id';

export function getTabSessionId(): string {
  let id = sessionStorage.getItem(TAB_ID_KEY);
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem(TAB_ID_KEY, id);
  }
  return id;
}

function storageKey(): string {
  return `privacyshield:session:${getTabSessionId()}`;
}

interface TabSessionData {
  accessToken?: string;
  organizationId?: string;
}

function readSession(): TabSessionData {
  try {
    const raw = sessionStorage.getItem(storageKey());
    return raw ? (JSON.parse(raw) as TabSessionData) : {};
  } catch {
    return {};
  }
}

function writeSession(data: TabSessionData): void {
  sessionStorage.setItem(storageKey(), JSON.stringify(data));
}

export function getTabAccessToken(): string {
  return readSession().accessToken || '';
}

export function setTabAccessToken(token: string): void {
  const current = readSession();
  writeSession({ ...current, accessToken: token });
}

export function getTabOrganizationId(): string {
  return readSession().organizationId || '';
}

export function setTabOrganizationId(organizationId: string): void {
  const current = readSession();
  writeSession({ ...current, organizationId });
}

export function clearTabSession(): void {
  sessionStorage.removeItem(storageKey());
}
