"use client";

import { createContext, useContext, useEffect, useState } from "react";

export type Identity = { userId: string; role: "so" | "manager"; name: string };

const STORAGE_KEY = "coverage-agent-identity";

const AuthContext = createContext<{
  identity: Identity | null;
  login: (identity: Identity) => void;
  logout: () => void;
}>({ identity: null, login: () => {}, logout: () => {} });

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) setIdentity(JSON.parse(raw));
    setHydrated(true);
  }, []);

  function login(next: Identity) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    setIdentity(next);
  }

  function logout() {
    localStorage.removeItem(STORAGE_KEY);
    setIdentity(null);
  }

  if (!hydrated) return null;

  return (
    <AuthContext.Provider value={{ identity, login, logout }}>{children}</AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
