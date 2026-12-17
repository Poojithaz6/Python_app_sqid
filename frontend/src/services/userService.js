import api from './api';

export const userService = {
  async listUsers() {
    const { data } = await api.get('/api/v1/users');
    return data;
  },

  async inviteUser(payload) {
    const { data } = await api.post('/api/v1/users', payload);
    return data;
  },

  async resendInvitation(userId) {
    const { data } = await api.post(`/api/v1/users/${userId}/resend-invitation`);
    return data;
  },

  async revokeInvitation(userId) {
    const { data } = await api.post(`/api/v1/users/${userId}/revoke-invitation`);
    return data;
  },

  async updateUserStatus(userId, status) {
    const { data } = await api.patch(`/api/v1/users/${userId}/status`, { status });
    return data;
  },

  async updateUserRole(userId, role) {
    const { data } = await api.patch(`/api/v1/users/${userId}/role`, { role });
    return data;
  },

  async sendResetLink(userId) {
    const { data } = await api.post(`/api/v1/users/${userId}/send-reset-link`);
    return data;
  },
};
