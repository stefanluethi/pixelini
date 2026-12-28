// The PC tool behind this page, if there is one: it reads any video with ffmpeg, downloads YouTube links and
// writes to a board on the cable. On a normal web server `tool` is null.
const token = document.querySelector('meta[name="pixelini-token"]').content;

export class ToolError extends Error {}

async function call(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { ...options, headers: { "X-Pixelini-Token": token, ...options.headers } });
  } catch {
    throw new ToolError("The PC tool does not answer. Is it still running?");
  }
  if (response.ok) return response;
  const reply = await response.json().catch(() => ({}));
  throw new ToolError(reply.error ?? "The PC tool reported a problem.");
}
const post = async (path, body) => (await call(path, { method: "POST", body: JSON.stringify(body) })).json();

async function finish(job, onProgress, signal) {
  signal?.addEventListener("abort", () => post(`api/jobs/${job.id}/cancel`, {}).catch(() => {}));
  while (job.state === "running") {
    onProgress(job.progress);
    await new Promise((done) => setTimeout(done, 250));
    job = await (await call(`api/jobs/${job.id}`)).json();
  }
  if (job.state === "cancelled") return null;
  if (job.state !== "done") throw new ToolError(job.message || "Stopped.");
  return job.result;
}

export const tool = token.startsWith("%") ? null : {
  info: async () => (await call("api/info")).json(),
  frames: async (id, query) => new Uint8Array(await (await call(`api/sources/${id}/frames?${new URLSearchParams(query)}`)).arrayBuffer()),
  upload: async (file) => (await call("api/upload", { method: "POST", body: file, headers: { "X-File-Name": encodeURIComponent(file.name) } })).json(),
  download: async (url, onProgress, signal) => finish(await post("api/fetch", { url }), onProgress, signal),
  write: async (data, onProgress) => finish(await (await call("api/flash", { method: "POST", body: data })).json(), onProgress),
};
