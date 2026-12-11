import { File, Paths } from 'expo-file-system';
import { fetch } from 'expo/fetch';

const base = (process.env.EXPO_PUBLIC_API_URL || '').replace(/\/$/, '');
let session;

async function request(path, body, token, mediaType = 'image/jpeg', method = 'POST') {
  if (!base) throw new Error('Set EXPO_PUBLIC_API_URL to the backend address.');
  const isFile = body instanceof File;
  const response = await fetch(base + path, {
    method,
    headers: {
      'Content-Type': isFile ? mediaType : 'application/json',
      ...(token ? { Authorization: 'Bearer ' + token } : {})
    },
    ...(method === 'GET' ? {} : { body: isFile ? body : JSON.stringify(body) })
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    const error = new Error(typeof problem.detail === 'string' ? problem.detail : 'Request failed (' + response.status + ')');
    error.status = response.status;
    throw error;
  }
  if (response.headers.get('content-type')?.startsWith('audio/wav')) return new Uint8Array(await response.arrayBuffer());
  return response.json();
}

function getSession(forceNew = false) {
  if (!session) {
    session = (async () => {
      const file = new File(Paths.document, 'kaarigar-demo-session.txt');
      if (!forceNew && file.exists) {
        const token = (await file.text()).trim();
        if (/^[a-f0-9]{32}$/.test(token)) return { token };
      }
      const created = await request('/sessions', {});
      file.write(created.token);
      return created;
    })().catch(error => { session = null; throw error; });
  }
  return session;
}

async function authenticatedRequest(path, body, mediaType, method) {
  const active = getSession();
  try {
    return await request(path, body, (await active).token, mediaType, method);
  } catch (error) {
    if (error.status !== 401) throw error;
    if (session === active) session = null;
    return request(path, body, (await getSession(true)).token, mediaType, method);
  }
}

export function api(path, body, mediaType) {
  return authenticatedRequest(path, body, mediaType, 'POST');
}

export function getSubmittedListings() {
  return authenticatedRequest('/submissions', undefined, undefined, 'GET');
}

export function uploadPhoto(uri) {
  return api('/images', new File(uri));
}
