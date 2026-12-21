import { useSyncExternalStore } from "react";
import { Download } from "lucide-react";
import { SidebarMenuButton } from "@/components/ui/sidebar";

type InstallEvent = Event & { prompt(): Promise<unknown> };
let pending: InstallEvent | null = null;
const changes = new EventTarget();

function update(event: InstallEvent | null) {
  pending = event;
  changes.dispatchEvent(new Event("change"));
}

// O navegador pode liberar a instalação antes do login.
window.addEventListener("beforeinstallprompt", event => {
  event.preventDefault();
  update(event as InstallEvent);
});
window.addEventListener("appinstalled", () => update(null));

function subscribe(notify: () => void) {
  changes.addEventListener("change", notify);
  return () => changes.removeEventListener("change", notify);
}

export function InstalarApp() {
  const event = useSyncExternalStore(subscribe, () => pending);
  if (!event || window.matchMedia("(display-mode: standalone)").matches) return null;

  return (
    <SidebarMenuButton tooltip="Instalar aplicativo" onClick={() => {
      update(null);
      event.prompt().catch(() => window.alert("Tente instalar pelo menu do navegador."));
    }}>
      <Download /><span>Instalar aplicativo</span>
    </SidebarMenuButton>
  );
}
