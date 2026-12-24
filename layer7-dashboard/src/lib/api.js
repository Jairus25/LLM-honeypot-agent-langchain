import axios from "axios";

const TOKEN_KEY = "layer7_access_token";

export const tokenStore = {
  get: () => {
    try {
      return sessionStorage.getItem(TOKEN_KEY);
    } catch {
      return window.__layer7_token || null;
    }
  },
  set: (token) => {
    try {
      sessionStorage.setItem(TOKEN_KEY, token);
    } catch {
      window.__layer7_token = token;
    }
  },
  clear: () => {
    try {
      sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      window.__layer7_token = null;
    }
  },
};

const api = axios.create({
  baseURL: "/api/v1",
  timeout: 15000,
});

api.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let onSessionExpired = null;
export function registerSessionExpiredHandler(fn) {
  onSessionExpired = fn;
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const isAuthEndpoint = error?.config?.url?.includes("/auth/login") ||
                           error?.config?.url?.includes("/auth/register");
    if (error?.response?.status === 401 && onSessionExpired && !isAuthEndpoint) {
      onSessionExpired();
    }
    return Promise.reject(error);
  }
);


export const authApi = {
  register: (username, password, role) =>
    api.post("/auth/register", { username, password, role }),

  login: (username, password) => {
    const params = new URLSearchParams();
    params.append('username', username);
    params.append('password', password);
    return api.post("/auth/login", params, {
      headers: { "Content-Type": "application/x-www-form-urlencoded" }
    });
  },

  logout: () => api.post("/auth/logout", {}),
};

export const userApi = {
  updateSettings: (new_api_id, new_api_hash) => {
    const parsedId = new_api_id ? parseInt(new_api_id, 10) : null;
    return api.post("/user/settings", {
      new_api_id: isNaN(parsedId) ? null : parsedId,
      new_api_hash
    });
  },
};

export const interceptionApi = {
  setupLink: (username, api_id, api_hash, phone) => {
    const parsedId = api_id ? parseInt(api_id, 10) : 0;
    return api.post("/interception/setup-link", {
      username,
      api_id: isNaN(parsedId) ? 0 : parsedId,
      api_hash,
      phone
    });
  },

  verifyCode: (username, code) =>
    api.post("/interception/verify-code", { username, code }),
  unlinkSession: () => api.post("/interception/unlink-telegram"),
  sessionStatus: () => api.get("/interception/session-status"),
};

// 🟢 NEW: Decision Gate engine lifecycle — persona listing, boot, status polling.
export const engineApi = {
  listPersonas: () => api.get("/personas"),
  boot: (persona) => api.post("/interception/boot-engine", { persona }),
  status: () => api.get("/interception/engine-status"),
  stop: () => api.post("/interception/stop-engine"),
  switchPersona: (persona) => api.put("/interception/persona", {persona}),
};

export const developerApi = {
  sandboxTurn: (persona, message, session_id) =>
    // Local generation and the audit can take multiple minutes on CPU.
    api.post("/developer/sandbox_turn", { persona, message, session_id }, { timeout: 300_000 }),
};

export const historyApi = {
  list: (username) => api.get(`/history/${encodeURIComponent(username)}`),
  clear: (username) => api.delete(`/history/clear/${username}`),
};

export default api;
