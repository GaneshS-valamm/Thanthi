import axios from 'axios';

// Configure your API base URL.
// All API calls will be prefixed with this.
const API_BASE_URL = 'http://localhost:8000/api';

export const apiClient = axios.create({
    baseURL: API_BASE_URL,
});

// Add a response interceptor to directly return the response data
// and handle errors globally.
apiClient.interceptors.response.use(
    response => response.data,
    error => {
        console.error('API Error:', error.response?.data?.detail || error.message);
        return Promise.reject(error);
    }
);
