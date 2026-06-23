import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import { AdminApp } from "./components/admin/AdminApp";
import "./i18n";
import "./index.css";

// Separate admin surface (plan-improvements W8): /admin renders the authenticated
// admin app; everything else is the citizen experience.
const isAdmin = window.location.pathname.replace(/\/+$/, "").endsWith("/admin");

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>{isAdmin ? <AdminApp /> : <App />}</React.StrictMode>,
);
