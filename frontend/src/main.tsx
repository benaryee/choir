import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "@fontsource-variable/besley/wght.css";
import "@fontsource-variable/atkinson-hyperlegible-next/wght.css";
import "@fontsource-variable/atkinson-hyperlegible-mono/wght.css";
import "./index.css";
import { applyTheme, savedTheme } from "./lib/theme";

// Before the first paint, so the page never flashes in another look.
applyTheme(savedTheme(), false);

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
