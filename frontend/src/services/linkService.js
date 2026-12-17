import api from './api';

export const linkService = {
  async createLink(payload) {
    const { data } = await api.post('/api/v1/links', payload);
    return data;
  },

  async listLinks(params = {}) {
    const query = {};
    if (params.workspaceId) query.workspace_id = params.workspaceId;
    if (params.search) query.search = params.search;
    if (params.includeTrashed) query.include_trashed = true;
    const { data } = await api.get('/api/v1/links', { params: query });
    return data;
  },

  async listSharedWithMe() {
    const { data } = await api.get('/api/v1/links/shared-with-me');
    return data;
  },

  async getLink(linkId) {
    const { data } = await api.get(`/api/v1/links/${linkId}`);
    return data;
  },

  async updateLink(linkId, payload) {
    const { data } = await api.patch(`/api/v1/links/${linkId}`, payload);
    return data;
  },

  async deleteLink(linkId) {
    const { data } = await api.delete(`/api/v1/links/${linkId}`);
    return data;
  },

  async restoreLink(linkId) {
    const { data } = await api.post(`/api/v1/links/${linkId}/restore`);
    return data;
  },

  async listShareRecipients() {
    const { data } = await api.get('/api/v1/links/share-recipients');
    return data;
  },

  async listLinkShares(linkId) {
    const { data } = await api.get(`/api/v1/links/${linkId}/shares`);
    return data;
  },

  async shareLink(linkId, payload) {
    const { data } = await api.post(`/api/v1/links/${linkId}/shares`, payload);
    return data;
  },

  async revokeLinkShare(linkId, userId) {
    const { data } = await api.delete(`/api/v1/links/${linkId}/shares/${userId}`);
    return data;
  },

  async getQrMeta(linkId) {
    const { data } = await api.get(`/api/v1/links/${linkId}/qr`);
    return data;
  },

  async fetchQrBlob(linkId, format = 'png') {
    const response = await api.get(`/api/v1/links/${linkId}/qr.${format}`, {
      responseType: 'blob',
    });
    return response.data;
  },

  async getLinkStats(linkId) {
    const { data } = await api.get(`/api/v1/links/${linkId}/stats`);
    return data;
  },
};
