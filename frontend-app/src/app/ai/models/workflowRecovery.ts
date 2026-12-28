// Tab-local, buyer-scoped guard for the Workflow builder (including Studio's
// embedded paid builder). No instructions, attachments or credentials are stored.
type RecoveryStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;
type StorageSource = () => RecoveryStorage;
const browserStorage: StorageSource = () => window.sessionStorage;
const prefix = "ancap-workflow-submitted-quote-v1:";
type Recovery = {status:"empty"|"blocked"} | {status:"pending"; quoteId:string};
const validId = (id: unknown): id is string =>
  typeof id === "string" && /^[A-Za-z0-9_-]{1,128}$/.test(id);

function read(storage: RecoveryStorage, ownerId: string): Recovery {
  if (!validId(ownerId)) return {status:"blocked"};
  const quoteId = storage.getItem(prefix + ownerId);
  if (quoteId === null) return {status:"empty"};
  return validId(quoteId) ? {status:"pending",quoteId} : {status:"blocked"};
}

export function restoreWorkflowQuote(ownerId: string, source: StorageSource = browserStorage): Recovery {
  try { return read(source(), ownerId); }
  catch { return {status:"blocked"}; }
}

export function persistWorkflowQuote(ownerId: string, quoteId: string, source: StorageSource = browserStorage): boolean {
  try {
    const storage = source();
    if (!validId(quoteId) || read(storage, ownerId).status !== "empty") return false;
    storage.setItem(prefix + ownerId, quoteId);
    return true;
  } catch { return false; }
}

export function clearWorkflowQuote(ownerId: string, quoteId: string, source: StorageSource = browserStorage): boolean {
  try {
    const storage = source();
    const found = read(storage, ownerId);
    if (found.status !== "pending" || found.quoteId !== quoteId) return false;
    storage.removeItem(prefix + ownerId);
    return true;
  } catch { return false; }
}
