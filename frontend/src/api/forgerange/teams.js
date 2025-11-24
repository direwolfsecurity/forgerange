import { api, handleApiError } from "./base";

export const Teams = {
  list: async () => {
    try {
      const res = await api.get("/teams/");
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  get: async (id) => {
    try {
      const res = await api.get(`/teams/${id}`);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  create: async (payload) => {
    try {
      const res = await api.post("/teams/", payload);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  update: async (id, payload) => {
    try {
      const res = await api.put(`/teams/${id}`, payload);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  delete: async (id) => {
    try {
      const res = await api.delete(`/teams/${id}`);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },
};
