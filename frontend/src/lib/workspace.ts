/**
 * Текущий workspace.
 * 1) localStorage (если пользователь выбрал)
 * 2) NEXT_PUBLIC_DEFAULT_WORKSPACE_ID
 * 3) fallback 1
 */
export function getWorkspaceId(): number {
  if (typeof window !== "undefined") {
    const raw = localStorage.getItem("workspace_id");
    if (raw) {
      const n = Number(raw);
      if (Number.isFinite(n) && n > 0) return n;
    }
  }
  const env = process.env.NEXT_PUBLIC_DEFAULT_WORKSPACE_ID;
  if (env) {
    const n = Number(env);
    if (Number.isFinite(n) && n > 0) return n;
  }
  return 1;
}

export function setWorkspaceId(id: number) {
  if (typeof window === "undefined") return;
  localStorage.setItem("workspace_id", String(id));
}
