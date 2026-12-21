import {apiFinanceiro} from "@/ambiente";
import {apiFetch} from "@/acesso";
import { useEffect, useState } from "react";

export type Canal = { nome:string; remetente:string; empresa:string; empreendimento:string; centro:string; piloto:string; ativo:boolean };
const vazio:Canal={nome:"", remetente:"", empresa:"", empreendimento:"", centro:"", piloto:"", ativo:false};
const campos = {nome:"Empreendimento", remetente:"WhatsApp da empresa", empresa:"Empresa Sienge", empreendimento:"Cód. empreendimento", centro:"Centro de custo", piloto:"WhatsApp de teste"};
const chave="laca-piloto-canais-v1";
export function mapa(lista: Canal[]) {
  return Object.fromEntries(lista.filter(c=>c.remetente).map(c=>[c.remetente,{
    empresa:Number(c.empresa), empreendimento:Number(c.empreendimento), centro:Number(c.centro), piloto:c.piloto, ativo:c.ativo
  }]));
}
function validar(lista: Canal[]) {
  for(const campo of ["remetente","empresa","empreendimento"] as const){
    const valores=lista.map(c=>c[campo]).filter(Boolean);
    if(new Set(valores).size!==valores.length)return "Valor repetido em "+campos[campo]+". Cada canal precisa de um vínculo exclusivo.";
  }
  for(const c of lista){
    if(c.empresa==="58")return "A empresa 58 está reservada ao simulador separado do centro 130.";
    for(const valor of [c.remetente,c.piloto])if(valor&&!/^55[0-9]{10,11}$/.test(valor))return "Use 55, DDD e número, somente dígitos.";
    if(c.piloto&&lista.some(l=>l.remetente===c.piloto))return "Use um telefone de teste diferente dos remetentes.";
    for(const valor of [c.empresa,c.centro,c.empreendimento])if(valor&&!/^[1-9][0-9]{0,8}$/.test(valor))return "Os códigos devem ser inteiros positivos.";
    if(c.ativo&&Object.keys(campos).some(k=>!String(c[k as keyof Canal]).trim()))return "Preencha todos os campos antes de habilitar a simulação.";
  }
  return "";
}
export default function Canais({salvar}:{salvar:(c:Canal[])=>void}){
  const [lista,set]=useState<Canal[]>([]);
  const [indice,selecionar]=useState(0);
  const [aviso,msg]=useState("");
  useEffect(()=>{
    const url = import.meta.env.MODE==="laura" ? "/teste-local/canais" :
      (apiFinanceiro) + "/zenvia/cobranca-manual/empreendimentos";
    (import.meta.env.MODE==="laura" ? fetch(url) : apiFetch(url)).then(r=>r.json()).then(registros=>{
      const base:Canal[]=registros.filter(r=>Number(r.empresa)!==58).slice(0,5).map(r=>({
        ...vazio, nome:r.nome, remetente:r.remetente || "", empresa:String(r.empresa||""),
        empreendimento:String(r.empreendimento||r.id), centro:String(r.centro||r.centro_custo)
      }));
      while(base.length<5)base.push({...vazio});
      const salvo=localStorage.getItem(chave);
      const cadastro:Canal[]=salvo?JSON.parse(salvo):base;
      if(cadastro.length!==5||validar(cadastro))throw Error();
      set(cadastro);salvar(cadastro);
    }).catch(()=>msg("Não foi possível carregar os canais locais."));
  },[salvar]);
  const c=lista[indice];
  function editar(p:Partial<Canal>){
    set(lista.map((item,i)=>i===indice?{...item,ativo:false,...p}:item));msg("Alteração ainda não salva.");
  }
  function gravar(){
    const erro=validar(lista);
    if(erro){msg(erro);return;}
    try{localStorage.setItem(chave,JSON.stringify(lista));salvar(lista);msg("Rascunho salvo neste navegador. Nenhuma mudança na Zenvia.");}
    catch{msg("Não foi possível gravar no navegador.");}
  }
  return <details className="mt-5 rounded-2xl border bg-card p-5" open>
    <summary className="cursor-pointer font-semibold">Canais de atendimento · {lista.filter(x=>x.ativo).length} de 5 em simulação</summary>
    <p className="mt-2 text-sm text-muted-foreground">Sugestões do cadastro de cobrança ou do rascunho deste navegador. Confirme empresa, centro e número antes de simular. A empresa 58 fica separada.</p>
    <div className="my-4 grid grid-cols-2 gap-2 md:grid-cols-5">{lista.map((item,i)=>
      <button key={i} aria-pressed={i===indice} onClick={()=>selecionar(i)} className={'rounded-xl border p-3 text-left text-sm '+(i===indice?'border-teal-600 ring-1 ring-teal-600':'')}>
        <span className="block text-xs text-muted-foreground">Canal {i+1} · {item.ativo?"Simulação":"Desligado"}</span>
        <strong className="block">{item.nome||"Disponível"}</strong>
        <span className="text-xs">{item.remetente?"Final "+item.remetente.slice(-4):"Sem número"}</span>
      </button>)}</div>
    {c&&<><div className="grid gap-3 sm:grid-cols-3">{(Object.keys(campos) as (keyof typeof campos)[]).map(k=>
      <label key={k} className="text-sm">{campos[k]}<input value={c[k]} onChange={e=>editar({[k]:e.target.value})} maxLength={k==="nome"?70:13} placeholder={k==="empresa"?"A confirmar":"Não cadastrado"} className="mt-1 w-full rounded-lg border bg-background p-2"/></label>)}</div>
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm">
      <label><input type="checkbox" checked={c.ativo} onChange={e=>editar({ativo:e.target.checked})}/> Habilitar apenas no simulador</label>
      <button onClick={gravar} className="rounded-lg bg-teal-800 px-4 py-2 text-white">Salvar rascunho local</button>
    </div></>}
    <button className="mt-3 text-xs underline" onClick={()=>{
      if(window.confirm("Apagar os rascunhos da Laura deste navegador e restaurar as sugestões?")){
        localStorage.removeItem(chave);window.location.reload();
      }
    }}>Apagar rascunhos e restaurar sugestões</button>
    <p role="status" className="mt-2 text-sm">{aviso}</p>
  </details>
}
