// src/api/forgerange/base.js
import axios from "axios";

export const api = axios.create({
  baseURL: "http://192.168.100.202:8000/api",
  withCredentials: true,                  // cookies enabled
});

// 401 handler: NEVER redirect during app bootstrap
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const status = err.response?.status ?? 0;

    // Only redirect if user is NOT on login and backend truly rejected session
    if (status === 401 && window.location.pathname !== "/login") {
      console.warn("Session expired — redirecting to login.");
      window.location.href = "/login";
    }

    return Promise.reject(err);
  }
);
