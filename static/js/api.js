/**
 * Cliente HTTP da API REST do Diário de Concertos.
 */

function buildQuery(params = {}) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

async function request(path, options = {}) {
  const { body, headers = {}, ...rest } = options;
  const finalHeaders = { ...headers };
  let finalBody = body;

  if (body && !(body instanceof FormData) && typeof body !== "string") {
    finalHeaders["Content-Type"] = "application/json";
    finalBody = JSON.stringify(body);
  }

  const response = await fetch(path, {
    credentials: "same-origin",
    headers: finalHeaders,
    body: finalBody,
    ...rest,
  });

  if (response.status === 401 && !path.startsWith("/api/auth/")) {
    window.dispatchEvent(new CustomEvent("auth:unauthorized"));
  }

  if (response.status === 204) {
    return null;
  }

  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json().catch(() => null)
    : await response.text().catch(() => null);

  if (!response.ok) {
    let message = `Erro HTTP ${response.status}`;
    if (payload && typeof payload === "object" && payload.detail) {
      if (typeof payload.detail === "string") {
        message = payload.detail;
      } else if (Array.isArray(payload.detail)) {
        message = payload.detail.map((item) => item.msg || JSON.stringify(item)).join("; ");
      }
    } else if (typeof payload === "string" && payload.trim()) {
      message = payload;
    }
    const err = new Error(message);
    err.status = response.status;
    err.payload = payload;
    throw err;
  }

  return payload;
}

export const api = {
  health: () => request("/api/health"),

  auth: {
    status: () => request("/api/auth/status"),
    login: (password) =>
      request("/api/auth/login", { method: "POST", body: { password } }),
    logout: () => request("/api/auth/logout", { method: "POST" }),
  },

  concerts: {
    list: (params) => request(`/api/concerts${buildQuery(params)}`),
    betStatus: () => request("/api/concerts/bet-status"),
    get: (id) => request(`/api/concerts/${id}`),
    create: (data) => request("/api/concerts", { method: "POST", body: data }),
    update: (id, data) => request(`/api/concerts/${id}`, { method: "PUT", body: data }),
    delete: (id) => request(`/api/concerts/${id}`, { method: "DELETE" }),
    uploadImage: (id, file) => {
      const formData = new FormData();
      formData.append("file", file);
      return request(`/api/concerts/${id}/program-image`, {
        method: "POST",
        body: formData,
      });
    },
    deleteImage: (id) =>
      request(`/api/concerts/${id}/program-image`, { method: "DELETE" }),
  },

  catalog: {
    searchWorks: (params) => request(`/api/works/search${buildQuery(params)}`),
    listComposers: (params) => request(`/api/composers${buildQuery(params)}`),
    createComposer: (data) => request("/api/composers", { method: "POST", body: data }),
    updateComposer: (id, data) =>
      request(`/api/composers/${id}`, { method: "PUT", body: data }),
    deleteComposer: (id) => request(`/api/composers/${id}`, { method: "DELETE" }),
    listWorks: (params) => request(`/api/works${buildQuery(params)}`),
    createWork: (data) => request("/api/works", { method: "POST", body: data }),
    updateWork: (id, data) => request(`/api/works/${id}`, { method: "PUT", body: data }),
    deleteWork: (id) => request(`/api/works/${id}`, { method: "DELETE" }),
  },

  entities: {
    list: (kind, params) => request(`/api/${kind}${buildQuery(params)}`),
    create: (kind, data) => request(`/api/${kind}`, { method: "POST", body: data }),
    update: (kind, id, data) =>
      request(`/api/${kind}/${id}`, { method: "PUT", body: data }),
    delete: (kind, id) => request(`/api/${kind}/${id}`, { method: "DELETE" }),
  },

  analytics: {
    overview: (params) => request(`/api/analytics/overview${buildQuery(params)}`),
    filters: () => request("/api/analytics/filters"),
    works: (params) => request(`/api/analytics/works${buildQuery(params)}`),
  },
};
