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
      {!isRegister && <div className="google-auth-wrap"><button type="button" className="google-sign-in-btn" onClick={() => void handleGoogleLogin()} disabled={submitting}>Continue with Google</button><div className="login-divider">or use email</div></div>}
      {isRegister && <div className="form-group"><label htmlFor="fullName">Full Name</label><input id="fullName" type="text" value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Enter your full name" required disabled={submitting} autoComplete="name" /></div>}
      <div className="form-group"><label htmlFor="email">Email</label><input id="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="Enter your email" required disabled={submitting} autoComplete="email" /></div>
      <div className="form-group"><label htmlFor="password">Password</label><input id="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder={isRegister ? "Create a secure password" : "Enter your password"} required disabled={submitting} autoComplete={isRegister ? "new-password" : "current-password"} /></div>
      {isRegister && <div className="form-group"><label htmlFor="confirmPassword">Confirm Password</label><input id="confirmPassword" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} placeholder="Confirm your password" required disabled={submitting} autoComplete="new-password" /></div>}
      <button type="submit" className="login-button" disabled={submitting}>{submitting ? "Processing..." : isRegister ? "Create Account" : "Sign In"}</button>
    </form>
    <div className="login-footer"><button type="button" className="link-button" onClick={() => { setIsRegister(!isRegister); setError(""); setPassword(""); setConfirmPassword(""); }} disabled={submitting}>{isRegister ? "Already have an account? Sign In" : "Don't have an account? Sign Up"}</button></div>
  </div></div>;
}

