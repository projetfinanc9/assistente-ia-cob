import { SomChamados } from "@/Indicadores";
import { SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar";
import { AppSidebar } from "@/components/AppSidebar";
import { usePerfil, type Area } from "@/acesso";
import { Navigate, useLocation, Outlet } from "react-router-dom";

const DashboardLayout = () => {
  const { email, pode } = usePerfil();
  const { pathname } = useLocation();
  const rotas: Record<string,Area> = {
    "/":"inicio", "/atendimento":"atendimento", "/chatbot":"chatbot", "/history":"historico",
    "/cobranca-config":"envios", "/inadimplencia":"envios", "/messages":"envios"
  };
  if(!pode(rotas[pathname.toLowerCase().replace(/\/+$/, "") || "/"] ?? "admin")){
    return <Navigate replace to={Object.keys(rotas).find(r=>pode(rotas[r])) || "/settings"}/>;
  }
  return (
    <SidebarProvider>
      <div className="min-h-screen flex w-full">
        <AppSidebar />
        <div className="min-w-0 flex-1 flex flex-col">
          <header className="h-16 border-b-[3px] border-orange-500 flex gap-3 items-center px-4 bg-slate-950 text-white">
            <SidebarTrigger />
            <span className="hidden text-sm font-medium sm:block">Laca Engenharia</span>
            <div className="ml-auto">{pode("atendimento") && <SomChamados />}</div>
            <span className="truncate text-sm text-slate-300">{email}</span>
            <b className="grid size-8 shrink-0 place-items-center rounded-full bg-slate-700 text-sm">{email[0].toUpperCase()}</b>
          </header>
          <main className="flex-1 bg-muted/60">
            <Outlet />
          </main>
        </div>
      </div>
    </SidebarProvider>
  );
};

export default DashboardLayout;
