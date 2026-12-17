import api, { API_BASE_URL } from './api';

export const authService = {
  async register(payload) {
    const { data } = await api.post('/api/v1/auth/register', payload);
    return data;
  },

  async login(payload) {
    const { data } = await api.post('/api/v1/auth/login', payload);
    return data;
  },

  async requestOtp(email) {
    const { data } = await api.post('/api/v1/auth/request-otp', { email });
    return data;
  },

  async verifyOtp(email, otp) {
    const { data } = await api.post('/api/v1/auth/verify-otp', { email, otp });
    return data;
  },

  async logout() {
    const { data } = await api.post('/api/v1/auth/logout');
    return data;
  },

  async getMe() {
    const { data } = await api.get('/api/v1/auth/me');
    return data;
  },

  async changePassword(newPassword) {
    const { data } = await api.post('/api/v1/auth/change-password', {
      new_password: newPassword,
    });
    return data;
  },

  async forgotPassword(email) {
    const { data } = await api.post('/api/v1/auth/forgot-password', { email });
    return data;
  },

  async resetPassword(token, newPassword) {
    const { data } = await api.post('/api/v1/auth/reset-password', {
      token,
      new_password: newPassword,
    });
    return data;
  },

  async acceptInvitation(token, password) {
    const { data } = await api.post('/api/v1/auth/accept-invitation', {
      token,
      password,
    });
    return data;
  },

  getGoogleLoginUrl() {
    return `${API_BASE_URL}/api/v1/auth/google`;
  },
};
