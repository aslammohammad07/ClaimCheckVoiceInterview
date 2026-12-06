// All calls to the FastAPI backend live here.

// A random id kept in this browser. When the server runs with ISOLATE_VISITORS=1 it
// keeps each visitor's interviews apart using this id (it is not a password).
function clientId() {
  try {
    let id = localStorage.getItem("claimcheck-client");
    if (!id) {
      id = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + Date.now())
        .replace(/[^A-Za-z0-9_-]/g, "");
      localStorage.setItem("claimcheck-client", id);
    }
    return id;
  } catch {
    return "";
  }
}

async function request(path, options = {}) {
  let res;
  try {
    const id = clientId();
    const headers = { ...(options.headers || {}), ...(id ? { "X-Client-Id": id } : {}) };
    res = await fetch(path, { ...options, headers });
  } catch {
    throw new Error("Cannot reach the server. Is the backend running on port 8000?");
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    /* response had no JSON body */
  }
  if (!res.ok) {
    throw new Error((data && data.detail) || `Request failed (${res.status})`);
  }
  return data;
}

const json = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const getOptions = () => request("/options");

export const uploadResume = (file) => {
  const form = new FormData();
  form.append("file", file);
  return request("/resume", { method: "POST", body: form });
};

export const startSession = (claims, persona, depth) =>
  request("/session/start", json({ claims, persona, depth }));

export const sendAnswer = (sid, answer, speech = null) =>
  request(`/session/${sid}/answer`, json({ answer, speech }));

// Upload a recorded answer; returns { text, speech } where speech = pace/pause metrics.
export const transcribe = (blob, filename, sid) => {
  const form = new FormData();
  form.append("audio", blob, filename);
  form.append("session_id", sid || "");
  return request("/transcribe", { method: "POST", body: form });
};

export const getReport = (sid) => request(`/session/${sid}/report`);

// Phase 3: saved interviews
export const getSessionState = (sid) => request(`/session/${sid}/state`);
export const endSession = (sid) => request(`/session/${sid}/end`, { method: "POST" });
export const listSessions = () => request("/sessions");
export const deleteSession = (sid) => request(`/sessions/${sid}`, { method: "DELETE" });
