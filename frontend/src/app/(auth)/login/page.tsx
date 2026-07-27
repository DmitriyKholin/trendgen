"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiClient, setAuthToken } from "@/lib/api";
import { setWorkspaceId } from "@/lib/workspace";

export default function LoginPage() {
  const [email, setEmail] = useState("admin@trendgen.app");
  const [password, setPassword] = useState("admin123");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const router = useRouter();

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    const formData = new URLSearchParams();
    formData.append("username", email);
    formData.append("password", password);

    try {
      const res = await apiClient.post("/auth/login", formData, {
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
      });
      setAuthToken(res.data.access_token);

      // подтянуть первый workspace
      try {
        const ws = await apiClient.get("/workspaces/me");
        if (Array.isArray(ws.data) && ws.data[0]?.id) {
          setWorkspaceId(ws.data[0].id);
        }
      } catch {
        /* fallback workspace_id=1 */
      }

      router.push("/trends");
    } catch (err) {
      setError("Ошибка входа. Проверь email/пароль или консоль браузера.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="w-full max-w-sm border rounded-xl shadow-sm p-8 bg-card">
      <h1 className="text-2xl font-bold mb-1">Вход в Trendgen</h1>
      <p className="text-sm text-muted-foreground mb-5">
        admin@trendgen.app / admin123
      </p>
      {error && <p className="text-red-500 mb-3 text-sm">{error}</p>}
      <form onSubmit={handleLogin} className="flex flex-col gap-4">
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="border p-2 rounded text-black dark:text-foreground dark:bg-background"
          placeholder="Email"
          autoComplete="username"
          required
        />
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="border p-2 rounded text-black dark:text-foreground dark:bg-background"
          placeholder="Пароль"
          autoComplete="current-password"
          required
        />
        <button
          type="submit"
          disabled={loading}
          className="bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white p-2 rounded font-medium"
        >
          {loading ? "Входим…" : "Войти"}
        </button>
      </form>
    </div>
  );
}
