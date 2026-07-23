import axios from 'axios';

const api = axios.create({
  baseURL: 'http://localhost:8000', // Leave blank so Vite proxy handles it locally
});

// Request interceptor to attach the Bearer token automatically to every request
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

export default api;
