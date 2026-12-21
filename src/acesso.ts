import {QueryClient} from "@tanstack/react-query";
import {createContext,useContext} from "react";
import {supabase} from "@/integrations/supabase/client";

export const queryClient = new QueryClient();
export const areas = {
  inicio:"Início, indicadores e mensagens recentes", envios:"Lembretes e inadimplência", historico:"Histórico de envios",
  atendimento:"Atendimento comercial", chatbot:"Chatbot", admin:"Administrador · acesso total",
};
export type Area = keyof typeof areas;
export type Perfil = {id:string; email:string; permissoes:Area[]};
export const Contexto = createContext<Perfil | null>(null);
export function usePerfil(){
  const perfil = useContext(Contexto)!;
  return {...perfil, pode:(area:Area)=>perfil.permissoes.includes("admin") || perfil.permissoes.includes(area)};
}
export const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/,"");
export async function apiFetch(url:string, options:RequestInit={}){
  if(new URL(url).origin !== new URL(base).origin) throw Error("Destino inválido");
  const {data:{session}} = await supabase.auth.getSession();
  if(!session) throw Error("Entre novamente");
  const headers = new Headers(options.headers);
  headers.delete("X-Zenvia-Preview-Key");
  headers.set("Authorization","Bearer "+session.access_token);
  return fetch(url,{...options,headers,cache:"no-store",redirect:"error"});
}
export async function sair(){
  await supabase.auth.signOut({scope:"local"});
  location.replace(location.pathname);
}
