import Entrada from "./Entrada";
import Equipe from "./pages/Equipe";
import CaixaLaura from "./pages/CaixaLaura";
import { useLaura } from "./useLaura";
import { lazy, Suspense } from "react";
const Laura = lazy(() => import("./pages/Laura"));
import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { queryClient } from "./acesso";
import { QueryClientProvider } from "@tanstack/react-query";
import { HashRouter, Navigate, Routes, Route } from "react-router-dom";
import Bloqueios from "./pages/Bloqueios";
import Assistentes from "./pages/Assistentes";
import Settings from "./pages/Settings";
import CobrancaConfig from "./pages/CobrancaConfig";
import Dashboard from "./pages/Dashboard";
import History from "./pages/History";
import Enterprises from "./pages/Enterprises";
import WhatsAppConfigs from "./pages/WhatsAppConfigs";
import NotFound from "./pages/NotFound";
import DashboardLayout from "./layouts/DashboardLayout";



const App = () => {
  const exibirLaura = useLaura();
  return (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <Entrada><HashRouter>
        <Routes>
          <Route path="/" element={<DashboardLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="history" element={<History />} />
            <Route path="usuarios" element={<Equipe />} />
            <Route path="atendimento" element={<CaixaLaura key="humano" modo="humano" />} />
            <Route path="chatbot" element={<CaixaLaura key="bot" modo="bot" />} />
            <Route path="messages" element={<Navigate to="/cobranca-config" replace />} />
            <Route path="inadimplencia" element={<CobrancaConfig key="inadimplencia" inadimplencia />} />
            <Route path="cobranca-config" element={<CobrancaConfig key="cobranca" />} />
            <Route path="enterprises" element={<Enterprises />} />
            <Route path="whatsapp-configs" element={<WhatsAppConfigs />} />
            <Route path="laura" element={exibirLaura ? <Suspense fallback={<p>Carregando…</p>}><Laura /></Suspense> : <Navigate to="/settings" replace />} />
            <Route path="bloqueios" element={<Bloqueios />} />
            <Route path="assistentes" element={<Assistentes />} />
            <Route path="settings" element={<Settings />} />
          </Route>
          {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </HashRouter></Entrada>
    </TooltipProvider>
  </QueryClientProvider>
);

};
export default App;
