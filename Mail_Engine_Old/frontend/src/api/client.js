// Simple wrapper around fetch for our FastAPI backend

const BASE_URL = '/api';

export const apiClient = {
  get: async (endpoint) => {
    const res = await fetch(`${BASE_URL}${endpoint}`);
    if (!res.ok) {
      let err = await res.text();
      try { err = JSON.parse(err).detail || err; } catch(e){}
      throw new Error(err);
    }
    return res.json();
  },
  post: async (endpoint, body = null, isFormData = false) => {
    const opts = { method: 'POST' };
    if (body) {
      if (isFormData) {
        opts.body = body;
      } else {
        opts.headers = { 'Content-Type': 'application/json' };
        opts.body = JSON.stringify(body);
      }
    }
    const res = await fetch(`${BASE_URL}${endpoint}`, opts);
    if (!res.ok) {
      let err = await res.text();
      try { err = JSON.parse(err).detail || err; } catch(e){}
      throw new Error(err);
    }
    return res.json();
  }
};
