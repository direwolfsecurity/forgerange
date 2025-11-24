import { api, handleApiError } from "./base";

export const Anchors = {
  list: async () => {
    try {
      const res = await api.get("/anchors/");
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  get: async (id) => {
    try {
      const res = await api.get(`/anchors/${id}`);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  create: async (payload) => {
    try {
      const res = await api.post("/anchors/", payload);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  update: async (id, payload) => {
    try {
      const res = await api.put(`/anchors/${id}`, payload);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  delete: async (id) => {
    try {
      const res = await api.delete(`/anchors/${id}`);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },
};
