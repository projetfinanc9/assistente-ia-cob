import { simular } from "./simularLaura";
import Canais, { mapa, type Canal } from "./CanaisLaura";
import { useState, useCallback } from "react";
import { Bot, RotateCcw, Send, ShieldCheck } from "lucide-react";
import CaixaLaura from "./CaixaLaura";

const exemplos = ["Quanto está em atraso?", "E a outra?", "Quantas parcelas em aberto?", "Já paguei", "Quero negociar", "Segunda via", "Sair"];
type Linha = { tipo: "cliente" | "laura" | "sistema"; texto: string };
const inicio: Linha = { tipo: "laura", texto: "Oi! Sou a Laura, assistente virtual da LACA. Como posso ajudar?" };

export default function Laura() {
  const [aba, escolherAba] = useState<"caixa" | "simulador">("caixa");
  const [piloto, perfil] = useState(true);
  const [linhas, atualizar] = useState<Linha[]>([inicio]);
  const [texto, escrever] = useState("");
  const [assunto, definir] = useState("inicio");
  const [ocupado, aguardar] = useState(false);
  function reiniciar(ativo: boolean) {
    perfil(ativo); definir("inicio"); escrever("");
    atualizar(ativo ? [inicio] : [{ tipo:"sistema", texto:"Este número está fora do piloto. Teste uma mensagem para conferir a rota." }]);
  }
  const [lista, canais] = useState<Canal[]>([]);
  const [numero, escolher] = useState("");
  const canal=lista.find(c=>c.remetente===numero && c.ativo);
  const salvar=useCallback((itens:Canal[])=>{canais(itens);escolher("");reiniciar(true)},[]);
  async function perguntar(mensagem: string) {
    if (!mensagem.trim() || ocupado) return;
    aguardar(true); escrever("");
    atualizar(l => [...l, { tipo:"cliente", texto:mensagem }]);
    try {
      const r = import.meta.env.MODE !== "laura" ? simular(mensagem, assunto, piloto) : await (async()=>{
      const res = await fetch("/teste-local/laura", {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({mensagem, assunto, perfil:piloto ? "piloto" : "outro", ...(canal?{canais:mapa(lista),remetente:numero,telefone:piloto?canal.piloto:""}:{})})});
      if (!res.ok) throw Error();
      return res.json();
      })();
      definir(r.assunto);
      atualizar(l => [...l, { tipo:r.texto ? "laura" : "sistema",
        texto:r.texto?.replace("[Teste LACA · dados fictícios] ", "") || (piloto ? "Simulação pausada. Clique em Reiniciar." : "Atendimento habitual. A Laura não respondeu.") }]);
    } catch {
      atualizar(l => [...l, {tipo:"sistema", texto:"Simulador indisponível. Tente novamente."}]);
    } finally { aguardar(false); }
  }
  return <div className="mx-auto max-w-5xl p-4 md:p-8">
    <h1 className="mt-2 text-3xl font-bold">Assistente IA · Laura</h1>
    <nav aria-label="Laura" className="my-4 flex gap-2">
      <button type="button" aria-pressed={aba === "caixa"} onClick={() => escolherAba("caixa")} className="rounded-md border px-3 py-2 text-sm aria-pressed:bg-muted">Atendimentos</button>
      <button type="button" aria-pressed={aba === "simulador"} onClick={() => escolherAba("simulador")} className="rounded-md border px-3 py-2 text-sm aria-pressed:bg-muted">Simulador</button>
    </nav>
    {aba === "caixa" ? <CaixaLaura /> : <>
    <p className="mt-2 text-sm text-muted-foreground">Cenário fictício de 16/12/2026 · Respostas programadas, sem envio de mensagens.</p>
    <fieldset disabled={ocupado}><Canais salvar={salvar}/></fieldset>
    <div className="mt-6 grid gap-5 md:grid-cols-[250px_1fr]">
      <aside className="rounded-2xl border bg-card p-5 self-start space-y-4">
        <label className="text-sm">Canal simulado<select className="mt-1 w-full rounded-lg border bg-background p-2" disabled={ocupado} value={numero} onChange={e=>{escolher(e.target.value);reiniciar(true)}}>
          <option value="">Empresa 58 · Centro 130</option>
          {lista.filter(c=>c.ativo).map(c=><option key={c.remetente} value={c.remetente}>{c.nome} · Empresa {c.empresa}</option>)}
        </select></label>
        <h2 className="font-semibold">Origem da mensagem</h2>
        {[true,false].map(v=><button key={String(v)} disabled={ocupado} aria-pressed={v===piloto} onClick={()=>reiniciar(v)}
          className={'block w-full text-left px-4 py-3 border rounded-xl text-sm '+(v===piloto?'bg-primary text-white':'')}>{v?'Número autorizado':'Outro número'}</button>)}
        <hr/><div className="flex gap-2 text-sm font-semibold"><ShieldCheck size={19}/> Ambiente isolado</div>
        <p className="text-sm leading-6 text-muted-foreground">Sem acesso ao WhatsApp, à OpenAI ou ao Sienge. Nenhuma mensagem sai desta tela.</p>
        <p className="text-xs">Não digite dados pessoais ou senhas.</p>
      </aside>
      <section className="overflow-hidden rounded-2xl border bg-card">
        <div className="flex gap-3 items-center bg-secondary text-white p-4"><Bot/> Laura · {canal?.nome || "Empresa 58"}
          <button className="ml-auto text-xs flex items-center gap-1" disabled={ocupado} onClick={()=>reiniciar(piloto)}><RotateCcw size={15}/>Reiniciar</button></div>
        <div role="log" className="h-80 flex flex-col-reverse gap-3 overflow-auto bg-background p-4 text-sm text-foreground">
          {[...linhas].reverse().map((m,i)=><div key={linhas.length-i} className={'rounded-xl p-3 max-w-[88%] break-words whitespace-pre-wrap '+(m.tipo==="cliente"?"bg-accent text-accent-foreground self-end":m.tipo==="laura"?"bg-card self-start":"bg-muted self-center")}>{m.texto}</div>)}
        </div>
        <div className="flex flex-wrap gap-2 p-4">{exemplos.map(t=><button className="text-xs rounded-full border px-3 py-2 hover:bg-muted" disabled={ocupado} key={t} onClick={()=>perguntar(t)}>{t}</button>)}</div>
        <form className="flex gap-2 p-4 pt-0" onSubmit={e=>{e.preventDefault();perguntar(texto)}}>
          <input maxLength={500} placeholder="Escreva como cliente…" aria-label="Mensagem fictícia" className="min-w-0 flex-1 rounded-lg border bg-background p-3 text-sm" value={texto} onChange={e=>escrever(e.target.value)}/>
          <button disabled={ocupado} aria-label="Simular" className="bg-primary text-white p-3 rounded-lg"><Send size={18}/></button>
        </form>
      </section>
    </div>
    </>}
  </div>;
}
