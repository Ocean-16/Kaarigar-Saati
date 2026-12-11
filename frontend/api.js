import { File } from 'expo-file-system';
import { fetch } from 'expo/fetch';

const base = (process.env.EXPO_PUBLIC_API_URL || '').replace(/\/$/, '');
let session;

async function request(path, body, token, mediaType = 'image/jpeg') {
  if (!base) throw new Error('Set EXPO_PUBLIC_API_URL to the backend address.');
  const isFile = body instanceof File;
  const response = await fetch(base + path, {
    method: 'POST',
    headers: {
      'Content-Type': isFile ? mediaType : 'application/json',
      ...(token ? { Authorization: 'Bearer ' + token } : {})
    },
    body: isFile ? body : JSON.stringify(body)
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Request failed (' + response.status + ')');
  }
  if (response.headers.get('content-type')?.startsWith('audio/wav')) return new Uint8Array(await response.arrayBuffer());
  return response.json();
}

export async function api(path, body, mediaType) {
  // Share one pending session request across camera, conversation and listing actions.
  if (!session) session = request('/sessions', {}).catch(error => { session = null; throw error; });
  return request(path, body, (await session).token, mediaType);
}

export function uploadPhoto(uri) {
  return api('/images', new File(uri));
}
