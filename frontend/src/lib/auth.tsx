import React, { createContext, useContext, useState, useEffect, ReactNode } from "react";
import { GoogleAuthProvider, createUserWithEmailAndPassword, inMemoryPersistence, onAuthStateChanged, setPersistence, signInWithEmailAndPassword, signInWithPopup, signOut, updateProfile, type User as FirebaseUser } from "firebase/auth";
import { API_BASE_URL } from "./api";
import { auth } from "./firebase";

type User = { id: string; username: string; email?: string; full_name?: string; photo_url?: string | null };
type AuthContextType = { user: User | null; token: string | null; loading: boolean; login: (email: string, password: string) => Promise<void>; register: (username: string, email: string, full_name: string, password: string) => Promise<void>; loginWithGoogle: () => Promise<void>; logout: () => void };
const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let unsubscribe: (() => void) | undefined;
    void setPersistence(auth, inMemoryPersistence).finally(() => {
      void signOut(auth).finally(() => {
        unsubscribe = onAuthStateChanged(auth, (firebaseUser) => void syncFirebaseUser(firebaseUser));
      });
    });
    return () => unsubscribe?.();
  }, []);

  async function syncFirebaseUser(firebaseUser: FirebaseUser | null) {
    if (!firebaseUser) { localStorage.removeItem("token"); setToken(null); setUser(null); setLoading(false); return; }
    try {
      const authToken = await firebaseUser.getIdToken();
      localStorage.setItem("token", authToken); setToken(authToken);
      const response = await fetch(API_BASE_URL + "/api/auth/me", { headers: { Authorization: "Bearer " + authToken } });
      if (!response.ok) throw new Error("Unable to load your Atlas profile");
      setUser((await response.json()) as User);
    } catch (error) { setUser(null); setToken(null); localStorage.removeItem("token"); console.error(error); }
    finally { setLoading(false); }
  }
  async function login(email: string, password: string) { await signInWithEmailAndPassword(auth, email, password); }
  async function register(_username: string, email: string, fullName: string, password: string) {
    const credential = await createUserWithEmailAndPassword(auth, email, password);
    if (fullName.trim()) await updateProfile(credential.user, { displayName: fullName.trim() });
  }
  async function loginWithGoogle() { await signInWithPopup(auth, new GoogleAuthProvider()); }
  function logout() { void signOut(auth); }
  return <AuthContext.Provider value={{ user, token, loading, login, register, loginWithGoogle, logout }}>{children}</AuthContext.Provider>;
}
export function useAuth() {
  const context = useContext(AuthContext);
  if (context === undefined) throw new Error("useAuth must be used within an AuthProvider");
  return context;
}


