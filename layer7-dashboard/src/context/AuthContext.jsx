import React, { createContext, useContext, useEffect, useMemo, useState, useCallback } from "react";
import { jwtDecode } from "jwt-decode";
import { authApi, tokenStore, registerSessionExpiredHandler } from "../lib/api";

const AuthContext = createContext(null);

function decodeUser(token) {
  if (!token) return null;
  let cleanToken = token;
  if (cleanToken.startsWith("b'") || cleanToken.startsWith('b"')) {
    cleanToken = cleanToken.slice(2, -1);
  }
  try {
    const payload = jwtDecode(token);
    return {
      username: payload.sub || payload.username,
      role: payload.role || "user",
      exp: payload.exp,
    };
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const token = tokenStore.get();
    if (!token) return null;
    const decoded = decodeUser(token);
    if (decoded && decoded.exp * 1000 > Date.now()) return decoded;
    tokenStore.clear();
    return null;
  });
  const [sessionExpired, setSessionExpired] = useState(false);

  const terminateSession = useCallback((expired = false) => {
    tokenStore.clear();
    setUser(null);
    if (expired) setSessionExpired(true);
  }, []);

  useEffect(() => {
    registerSessionExpiredHandler(() => terminateSession(true));
  }, [terminateSession]);

  useEffect(() => {
    if (!user?.exp) return;
    const msLeft = user.exp * 1000 - Date.now();
    if (msLeft <= 0) {
      terminateSession(true);
      return;
    }
    const timer = setTimeout(() => terminateSession(true), msLeft);
    return () => clearTimeout(timer);
  }, [user, terminateSession]);

  const login = useCallback(async (username, password) => {
    const { data } = await authApi.login(username, password);
    tokenStore.set(data.access_token);
    const decoded = decodeUser(data.access_token);
    setUser(decoded);
    return decoded;
  }, []);

  const register = useCallback(async (username, password, role) => {
    await authApi.register(username, password, role);
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      // ignore network errors on logout — still clear local session
    }
    terminateSession(false);
  }, [terminateSession]);

  const dismissSessionExpired = useCallback(() => setSessionExpired(false), []);

  const value = useMemo(
    () => ({ user, login, register, logout, sessionExpired, dismissSessionExpired }),
    [user, login, register, logout, sessionExpired, dismissSessionExpired]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
