// Remembers the show in this browser, so that it survives when a phone drops the page from memory.
// Everything here may fail (private windows, full storage); the page then simply starts fresh.
let database;
function open() {
  return database ??= new Promise((resolve, reject) => {
    const request = indexedDB.open("pixelini", 1);
    request.onupgradeneeded = () => { request.result.createObjectStore("files"); request.result.createObjectStore("state"); };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}
async function run(store, mode, action) {
  const db = await open();
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(store, mode), request = action(transaction.objectStore(store));
    transaction.oncomplete = () => resolve(request.result);
    transaction.onerror = transaction.onabort = () => reject(transaction.error);
  });
}
export const loadState = () => run("state", "readonly", (s) => s.get("show")).catch(() => undefined);
export const saveState = (state) => run("state", "readwrite", (s) => s.put(state, "show")).catch(() => {});
export const loadFile = (id) => run("files", "readonly", (s) => s.get(id)).catch(() => undefined);
export const saveFile = (id, file) => run("files", "readwrite", (s) => s.put(file, id)).catch(() => {});
export const dropFile = (id) => run("files", "readwrite", (s) => s.delete(id)).catch(() => {});
