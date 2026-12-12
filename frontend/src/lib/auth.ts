export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("nova_token");
}

export function getRole(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("nova_role");
}

export function logout(): void {
  localStorage.removeItem("nova_token");
  localStorage.removeItem("nova_role");
  window.location.href = "/login";
}
