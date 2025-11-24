// src/api/forgerange/users.js
import { api, handleApiError } from "./base";

export const UsersAPI = {
  list: async () => {
    try {
      const res = await api.get("/users/");
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  create: async (data) => {
    try {
      // expected: { username, email, password, role }
      const res = await api.post("/users/", data);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  update: async (id, data) => {
    try {
      // expected: partial update data (username, email, role, password?)
      const res = await api.put(`/users/${id}`, data);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },

  remove: async (id) => {
    try {
      const res = await api.delete(`/users/${id}`);
      return res.data;
    } catch (e) {
      handleApiError(e);
    }
  },
};
