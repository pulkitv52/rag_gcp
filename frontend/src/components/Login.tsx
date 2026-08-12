import React, { useState, FormEvent } from "react";
import { useAuth } from "../lib/auth";

export function Login() {
  const { login, register, loginWithGoogle } = useAuth();
  const [isRegister, setIsRegister] = useState(false);
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleGoogleLogin() {
    setError(""); setSubmitting(true);
    try { await loginWithGoogle(); } catch (err) { setError(err instanceof Error ? err.message : "Google sign-in failed"); } finally { setSubmitting(false); }
  }
  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError("");
    const cleanEmail = email.trim();
    if (!cleanEmail || !password) { setError("Please fill in all required fields."); return; }
    if (isRegister && (!fullName.trim() || !confirmPassword)) { setError("Please fill in all required fields."); return; }
    if (isRegister && password !== confirmPassword) { setError("Passwords do not match."); return; }
    setSubmitting(true);
    try {
      if (isRegister) await register(cleanEmail.split("@")[0], cleanEmail, fullName.trim(), password);
      else await login(cleanEmail, password);
    } catch (err) { setError(err instanceof Error ? err.message : "Authentication failed"); } finally { setSubmitting(false); }
  }

  return <div className="login-container"><div className="login-card">
    <div className="login-header"><div className="brand-badge large">A</div><h1>Atlas Intelligence</h1><p className="muted">{isRegister ? "Create your account to start asking Atlas" : "Sign in to access your intelligent workspace"}</p></div>
    <form onSubmit={handleSubmit} className="login-form">
      {error && <div className="error-banner">{error}</div>}
      {!isRegister && <div className="google-auth-wrap"><button type="button" className="google-sign-in-btn" onClick={() => void handleGoogleLogin()} disabled={submitting}><svg className="google-icon" viewBox="0 0 24 24" aria-hidden="true"><path fill="#4285F4" d="M21.35 12.23c0-.7-.06-1.37-.18-2.02H12v3.82h5.24a4.48 4.48 0 0 1-1.94 2.94v2.45h3.14c1.84-1.7 2.91-4.2 2.91-7.19Z"/><path fill="#34A853" d="M12 21.75c2.63 0 4.84-.87 6.45-2.33l-3.14-2.45c-.87.58-1.98.92-3.31.92-2.54 0-4.69-1.72-5.46-4.03H3.3v2.53A9.74 9.74 0 0 0 12 21.75Z"/><path fill="#FBBC05" d="M6.54 13.86a5.85 5.85 0 0 1 0-3.72V7.61H3.3a9.75 9.75 0 0 0 0 8.78l3.24-2.53Z"/><path fill="#EA4335" d="M12 6.11c1.43 0 2.71.49 3.72 1.46l2.79-2.79C16.84 3.23 14.63 2.25 12 2.25a9.74 9.74 0 0 0-8.7 5.36l3.24 2.53C7.31 7.83 9.46 6.11 12 6.11Z"/></svg><span>Continue with Google</span></button><div className="login-divider">or use email</div></div>}
      {isRegister && <div className="form-group"><label htmlFor="fullName">Full Name</label><input id="fullName" type="text" value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Enter your full name" required disabled={submitting} autoComplete="name" /></div>}
      <div className="form-group"><label htmlFor="email">Email</label><input id="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="Enter your email" required disabled={submitting} autoComplete="email" /></div>
      <div className="form-group"><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder={isRegister ? "Create a secure password" : "Enter your password"} required disabled={submitting} autoComplete={isRegister ? "new-password" : "current-password"} /></div>
      {isRegister && <div className="form-group"><label htmlFor="confirmPassword">Confirm Password</label><input id="confirmPassword" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} placeholder="Confirm your password" required disabled={submitting} autoComplete="new-password" /></div>}
      <button type="submit" className="login-button" disabled={submitting}>{submitting ? "Processing..." : isRegister ? "Create Account" : "Sign In"}</button>
    </form>
    <div className="login-footer"><button type="button" className="link-button" onClick={() => { setIsRegister(!isRegister); setError(""); setPassword(""); setConfirmPassword(""); }} disabled={submitting}>{isRegister ? "Already have an account? Sign In" : "Don't have an account? Sign Up"}</button></div>
  </div></div>;
}


