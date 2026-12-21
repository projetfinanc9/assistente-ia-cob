import { InstalarApp } from "./InstalarApp";
import { MinhaSenha } from "./MinhaSenha";
import {useIndicadores} from "@/Indicadores";
import {Bot,Home,Settings,History,Send,Moon,Sun,MessagesSquare,ChevronDown,Bell,ClockAlert,LogOut} from "lucide-react";
import {useTheme} from "next-themes";
import {Link,useLocation} from "react-router-dom";
import {useState} from "react";
import {Sidebar,SidebarContent,SidebarFooter,SidebarMenuButton,useSidebar} from "@/components/ui/sidebar";
import {usePerfil,sair} from "@/acesso";

export function AppSidebar(){
  const {pode}=usePerfil();
  const {data,isError}=useIndicadores();
  const {theme,setTheme}=useTheme();
  const {pathname}=useLocation();
  const {setOpenMobile,setOpen}=useSidebar();
  const envio=["/cobranca-config","/inadimplencia"].includes(pathname);
  const [aberto,abrir]=useState(envio);
  function item(to:string,label:string,Icon:typeof Home,ativo=pathname===to){
    return <SidebarMenuButton tooltip={label} asChild isActive={ativo} className="h-11 rounded-lg px-3 data-[active=true]:shadow-[inset_3px_0_0_var(--sidebar-primary)]">
      <Link to={to} onClick={()=>setOpenMobile(false)}><Icon/><span>{label}</span>
        {to==="/atendimento" && data?.ativa && !isError && <b aria-label={data.pendentes+" aguardando atendimento"} aria-live="polite"
          className="ml-auto rounded-full bg-sidebar-primary px-1.5 text-xs text-sidebar-primary-foreground group-data-[collapsible=icon]:absolute group-data-[collapsible=icon]:-right-1 group-data-[collapsible=icon]:top-0">{data.pendentes}</b>}
      </Link>
    </SidebarMenuButton>
  }
  return <Sidebar collapsible="icon">
    <div className="flex h-16 items-center gap-2 border-b-[3px] border-primary bg-secondary dark:bg-card px-2 text-white">
      <b className="grid size-8 shrink-0 place-items-center rounded-lg bg-sidebar-primary text-xl text-sidebar-primary-foreground">L</b>
      <span className="whitespace-nowrap text-sm tracking-widest group-data-[collapsible=icon]:hidden"><b>LACA</b> Financeiro</span>
    </div>
    <SidebarContent className="gap-1 p-2 pt-5">
      {pode("inicio")&&item("/","Início",Home)}
      {pode("envios")&&<>
        <SidebarMenuButton className="h-11 px-3" tooltip="Envio de mensagens" aria-expanded={aberto} onClick={()=>{setOpen(true);abrir(!aberto)}}>
          <Send/><span>Envio de mensagens</span><ChevronDown className={aberto?"ml-auto rotate-180":"ml-auto"}/>
        </SidebarMenuButton>
        {aberto&&<div className="ml-5 border-l pl-2 group-data-[collapsible=icon]:hidden">{item("/cobranca-config","Lembretes",Bell)}{item("/inadimplencia","Inadimplência",ClockAlert)}</div>}
      </>}
      {pode("atendimento")&&item("/atendimento","Atendimento comercial",MessagesSquare)}
      {pode("chatbot")&&item("/chatbot","Chatbot",Bot)}
      {pode("historico")&&item("/history","Histórico de envios",History)}
    </SidebarContent>
    <SidebarFooter className="border-t">
      {pode("admin")&&item("/settings","Configurações",Settings,["/settings","/usuarios","/enterprises","/whatsapp-configs","/laura"].includes(pathname))}
      <InstalarApp />
      <MinhaSenha />
      <SidebarMenuButton tooltip="Alterar tema" onClick={()=>setTheme(theme==="dark"?"light":"dark")}>{theme==="dark"?<Sun/>:<Moon/>}<span>{theme==="dark"?"Tema claro":"Tema escuro"}</span></SidebarMenuButton>
      <SidebarMenuButton tooltip="Sair" onClick={sair}><LogOut/><span>Sair</span></SidebarMenuButton>
    </SidebarFooter>
  </Sidebar>
}
