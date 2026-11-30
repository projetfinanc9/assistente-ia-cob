import { Home, Settings, History, Bell, CircleAlert, Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { NavLink } from "react-router-dom";
import { LacaLogo } from "@/components/LacaLogo";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";

const menuItems = [
  { title: "Dashboard", url: "/", icon: Home },
  { title: "Histórico", url: "/history", icon: History },
  { title: "Inadimplência", url: "/inadimplencia", icon: CircleAlert },
  { title: "Cobrança", url: "/cobranca-config", icon: Bell },
  { title: "Configurações", url: "/settings", icon: Settings },
];

export function AppSidebar() {
  const { open } = useSidebar();
  const { theme, setTheme } = useTheme();
  const temaEscuro = theme === "dark";

  return (
    <Sidebar collapsible="icon">
      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel className="flex items-center gap-2 px-2">
            <LacaLogo className="h-6 w-6" />
            {open && <span className="font-semibold">Laca Financeiro</span>}
          </SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {menuItems.map((item) => (
                <SidebarMenuItem key={item.title}>
                  <SidebarMenuButton asChild>
                    <NavLink
                      to={item.url}
                      className={({ isActive }) =>
                        isActive ? "bg-sidebar-accent" : ""
                      }
                    >
                      <item.icon className="h-4 w-4" />
                      <span>{item.title}</span>
                    </NavLink>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter className="border-t border-sidebar-border">
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton
              type="button"
              role="switch"
              aria-label="Tema escuro"
              aria-checked={temaEscuro}
              tooltip={temaEscuro ? "Usar tema claro" : "Usar tema escuro"}
              onClick={() => setTheme(temaEscuro ? "light" : "dark")}
            >
              {temaEscuro ? <Moon aria-hidden="true" /> : <Sun aria-hidden="true" />}
              <span>{temaEscuro ? "Tema escuro" : "Tema claro"}</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
    </Sidebar>
  );
}
