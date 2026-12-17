import axios from 'axios';

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
).replace(/\/+$/, '');

function isLoopbackHost(hostname) {
  return hostname === 'localhost' || hostname === '127.0.0.1' || hostname === '[::1]';
}

/**
 * Resolve the clickable href for opening a short link from the UI.
 * In local dev, clicking via the local backend avoids network firewalls blocking
 * public tunnel domains while QR codes and copied URLs keep link.short_url.
 */
export function getShortRedirectHref(link) {
  if (!link) return '#';
  if (typeof window !== 'undefined' && isLoopbackHost(window.location.hostname) && link.short_code) {
    try {
      const apiHost = new URL(API_BASE_URL).hostname;
      if (isLoopbackHost(apiHost)) {
        return `${API_BASE_URL}/${link.short_code}`;
      }
    } catch {
      // Fall back to link.short_url below.
    }
  }
  return link.short_url || (link.short_code ? `${API_BASE_URL}/${link.short_code}` : '#');
}

let onUnauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  onUnauthorizedHandler = handler;
}

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

const PUBLIC_AUTH_PATHS = new Set([
  '/api/v1/auth/login',
  '/api/v1/auth/register',
  '/api/v1/auth/request-otp',
  '/api/v1/auth/verify-otp',
  '/api/v1/auth/forgot-password',
  '/api/v1/auth/reset-password',
  '/api/v1/auth/accept-invitation',
  '/api/v1/auth/me',
]);

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    const url = error?.config?.url || '';
    const isPublicAuthCall = PUBLIC_AUTH_PATHS.has(url);

    if (status === 401 && !isPublicAuthCall && onUnauthorizedHandler) {
      onUnauthorizedHandler();
    }

    return Promise.reject(error);
  }
);

export default api;
