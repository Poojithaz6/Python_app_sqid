import api from './api';

export const workspaceService = {
  async listWorkspaces() {
    const { data } = await api.get('/api/v1/workspaces');
    return data;
  },

  async createWorkspace(payload) {
    const { data } = await api.post('/api/v1/workspaces', payload);
    return data;
  },

  async getWorkspace(workspaceId) {
    const { data } = await api.get(`/api/v1/workspaces/${workspaceId}`);
    return data;
  },

  async listMembers(workspaceId) {
    const { data } = await api.get(`/api/v1/workspaces/${workspaceId}/members`);
    return data;
  },

  async listAvailableUsers(workspaceId) {
    const { data } = await api.get(`/api/v1/workspaces/${workspaceId}/available-users`);
    return data;
  },

  async addMember(workspaceId, userId) {
    const { data } = await api.post(`/api/v1/workspaces/${workspaceId}/members`, {
      user_id: userId,
    });
    return data;
  },

  async removeMember(workspaceId, userId) {
    const { data } = await api.delete(`/api/v1/workspaces/${workspaceId}/members/${userId}`);
    return data;
  },

  async archiveWorkspace(workspaceId) {
    const { data } = await api.patch(`/api/v1/workspaces/${workspaceId}/archive`);
    return data;
  },
};
