import { initializeApp } from "firebase/app";

export const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY || "AIzaSyDdKhg6tDbeREMOp6Nw6ym2ttnCPYZXXV0",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || "ask-atlas-504009.firebaseapp.com",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID || "ask-atlas-504009",
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET || "ask-atlas-504009.firebasestorage.app",
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID || "272318884094",
  appId: import.meta.env.VITE_FIREBASE_APP_ID || "1:272318884094:web:03cd78af8e2fcf341c1daf"
};

export const app = initializeApp(firebaseConfig);
