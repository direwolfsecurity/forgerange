// src/lib/api.ts
import axios from "axios";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://192.168.100.202:8000",
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

// Helper wrappers
export const get = (url: string) => api.get(url).then(res => res.data);
export const post = (url: string, data?: any) =>
  api.post(url, data).then(res => res.data);
export const put = (url: string, data?: any) =>
  api.put(url, data).then(res => res.data);
export const del = (url: string) => api.delete(url).then(res => res.data);

export default api;

