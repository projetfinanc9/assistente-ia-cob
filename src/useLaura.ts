import { useSyncExternalStore } from "react";

const key = "laca-ocultar-laura";
const evento = "laca-visibilidade-laura";
function subscribe(onChange: () => void) {
  window.addEventListener(evento, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(evento, onChange);
    window.removeEventListener("storage", onChange);
  };
}
export function useLaura() {
  return useSyncExternalStore(subscribe, () => {
    try { return localStorage.getItem(key) !== "1"; } catch { return false; }
  });
}
export function mostrarLaura(visivel: boolean) {
  localStorage.setItem(key, visivel ? "0" : "1");
  window.dispatchEvent(new Event(evento));
}
