export function extractApiError(error, fallback = 'Something went wrong. Please try again.') {
  if (!error) return fallback;

  if (!error.response) {
    return 'Unable to reach the SNIP server. Please check your connection and backend URL.';
  }

  const { status, data } = error.response;

  if (status === 422 && Array.isArray(data?.errors) && data.errors.length > 0) {
    return data.errors
      .map((item) => {
        const rawField = String(item.field || '').replace(/^body\./, '');
        return rawField ? `${rawField}: ${item.message}` : item.message;
      })
      .join(' • ');
  }

  if (typeof data?.detail === 'string' && data.detail.trim()) {
    return data.detail;
  }

  if (Array.isArray(data?.detail) && data.detail.length > 0) {
    return data.detail
      .map((d) => d.msg || d.message || JSON.stringify(d))
      .join(' • ');
  }

  if (typeof data?.message === 'string' && data.message.trim()) {
    return data.message;
  }

  const statusDefaults = {
    400: 'Invalid request. Please review your input.',
    401: 'Your session is invalid or has expired. Please log in again.',
    403: 'You do not have permission to perform this action.',
    404: 'The requested resource was not found.',
    409: 'This action conflicts with existing data.',
    410: 'This link or resource is no longer available.',
    429: 'Too many attempts. Please wait before trying again.',
    500: 'An unexpected server error occurred.',
    502: 'Upstream email or authentication service is unavailable.',
    503: 'Service temporarily unavailable.',
  };

  return statusDefaults[status] || fallback;
}
