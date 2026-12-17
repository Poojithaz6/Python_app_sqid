export function validatePasswordStrength(password, email = '') {
  if (!password || password.length < 12) {
    return 'Password must contain at least 12 characters.';
  }
  if (!/[A-Z]/.test(password)) {
    return 'Password must include an uppercase letter.';
  }
  if (!/[a-z]/.test(password)) {
    return 'Password must include a lowercase letter.';
  }
  if (!/[0-9]/.test(password)) {
    return 'Password must include a number.';
  }
  if (!/[^a-zA-Z0-9]/.test(password)) {
    return 'Password must include a special character.';
  }
  if (email && password.trim().toLowerCase() === email.trim().toLowerCase()) {
    return 'Password cannot be the same as your email address.';
  }
  return null;
}

export function isValidHttpUrl(value) {
  try {
    const parsed = new URL(value);
    return (parsed.protocol === 'http:' || parsed.protocol === 'https:') && Boolean(parsed.host);
  } catch {
    return false;
  }
}

export function validateAlias(alias, role) {
  const cleaned = alias.trim();
  if (!cleaned) return null;
  if (cleaned.length > 40 || !/^[a-zA-Z0-9-]+$/.test(cleaned)) {
    return 'Custom alias may only contain letters, numbers, and hyphens (1–40 chars).';
  }
  if (cleaned.length <= 3 && role !== 'Coordinator') {
    return 'Aliases of 3 characters or fewer are restricted to Coordinators.';
  }
  return null;
}
