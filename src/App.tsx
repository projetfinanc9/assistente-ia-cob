import { Toaster } from "@/components/ui/toaster";
import { Toaster as Sonner } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { HashRouter, Navigate, Routes, Route } from "react-router-dom";
import Settings from "./pages/Settings";
import CobrancaConfig from "./pages/CobrancaConfig";
import Dashboard from "./pages/Dashboard";
import History from "./pages/History";
import Enterprises from "./pages/Enterprises";
import WhatsAppConfigs from "./pages/WhatsAppConfigs";
import NotFound from "./pages/NotFound";
import DashboardLayout from "./layouts/DashboardLayout";

const queryClient = new QueryClient();

const App = () => (
  <QueryClientProvider client={queryClient}>
    <TooltipProvider>
      <Toaster />
      <Sonner />
      <HashRouter>
        <Routes>
          <Route path="/" element={<DashboardLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="history" element={<History />} />
            <Route path="messages" element={<Navigate to="/inadimplencia" replace />} />
            <Route path="inadimplencia" element={<CobrancaConfig key="inadimplencia" inadimplencia />} />
            <Route path="cobranca-config" element={<CobrancaConfig key="cobranca" />} />
            <Route path="enterprises" element={<Enterprises />} />
            <Route path="whatsapp-configs" element={<WhatsAppConfigs />} />
            <Route path="settings" element={<Settings />} />
          </Route>
          {/* ADD ALL CUSTOM ROUTES ABOVE THE CATCH-ALL "*" ROUTE */}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </HashRouter>
    </TooltipProvider>
  </QueryClientProvider>
);

export default App;
