import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bot, History, Power, RefreshCw, ShieldCheck } from "lucide-react";
import { apiFetch, base } from "@/acesso";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { AlertDialog, AlertDialogContent, AlertDialogHeader, AlertDialogTitle,
  AlertDialogDescription, AlertDialogFooter, AlertDialogCancel } from "@/components/ui/alert-dialog";

const rotulos = { desativado: "Desativado", teste: "Teste", producao: "Produção" };
type Modo = keyof typeof rotulos;
type Canal = { id:number; nome:string; empreendimento:string; numero:string; piloto:string; motivo:string; modo:Modo };
type Mudanca = { alvo:number; modo:Modo };
type Painel = { revisao:number; canais:Canal[]; historico:(Mudanca & { revisao:number; criado_em:string; autor:string })[] };
const url = base + "/assistentes";
const cores = { desativado:"bg-muted text-muted-foreground", teste:"bg-amber-500/15 text-amber-800 dark:text-amber-300",
  producao:"bg-emerald-500/15 text-emerald-800 dark:text-emerald-300" };

export default function Assistentes(){
  const [dados,setDados]=useState<Painel>();
  const [pedido,setPedido]=useState<Mudanca>();
  const [ocupado,setOcupado]=useState(true);
  const [erro,setErro]=useState("");
  const [aviso,setAviso]=useState("");
  const nome=(id:number)=>dados?.canais.find(c=>c.id===id)?.nome ?? "Todas";
  async function atualizar(acao?:Mudanca){
    setOcupado(true);
    setErro("");
    setAviso("");
    try {
      if(acao){
        const r=await apiFetch(url,{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({...acao,revisao:dados?.revisao,confirmar:true})});
        if(!r.ok){
          const detalhe=(await r.json()).detail;
          throw new Error(typeof detalhe==="string"?detalhe:"Não foi possível salvar. Atualize o painel.");
        }
        setAviso("Alteração registrada no histórico.");
      }
      const r=await apiFetch(url);
      if(!r.ok) throw new Error("Não foi possível consultar os modos. Tente atualizar.");
      setDados(await r.json());
    }catch(e){
      setErro(e instanceof Error?e.message:"Falha de conexão. Atualize o painel para conferir o estado.");
    }finally{
      setOcupado(false);
      setPedido(undefined);
    }
  }
  useEffect(()=>{void atualizar()},[]);
  const bloqueado=ocupado || !!erro;
  return <main className="mx-auto max-w-6xl space-y-6 p-4 md:p-7">
    <Link to="/settings" className="text-sm text-muted-foreground hover:underline">← Configurações</Link>
    <header className="flex flex-wrap items-center justify-between gap-4">
      <div><h1 className="text-3xl font-bold tracking-tight">Assistentes virtuais</h1>
        <p className="mt-1 text-sm text-muted-foreground">Controle o atendimento automático de cada WhatsApp.</p></div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" disabled={ocupado} onClick={()=>atualizar()}><RefreshCw className={ocupado?"animate-spin":""} size={16}/> Atualizar</Button>
        <Button variant="destructive" disabled={bloqueado || !dados?.canais.some(c=>c.modo!=="desativado")}
          onClick={()=>setPedido({alvo:0,modo:"desativado"})}><Power size={16}/> Desativar todas</Button>
      </div>
    </header>
    {erro && <p role="alert" className="rounded-lg border border-destructive p-3">{erro}</p>}
    {aviso && <p role="status">{aviso}</p>}
    {!dados && ocupado && <p>Consultando canais…</p>}
    {dados && <>
      <div className="flex items-start gap-3 rounded-lg bg-accent p-4 text-sm text-accent-foreground">
        <ShieldCheck className="shrink-0" size={20}/>
        <p><strong>Teste</strong> atende apenas o WhatsApp autorizado. <strong>Produção</strong> atende todos os clientes do canal.
        Ao desativar, os chamados humanos em andamento e os envios de cobrança continuam.</p>
      </div>
      <section aria-label="Canais" className="grid gap-4 lg:grid-cols-2">
        {dados.canais.map(c=><Card key={c.id} className="space-y-5 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-primary/10 p-3 text-primary"><Bot/></div>
              <div><h2 className="text-xl font-semibold">{c.nome}</h2><p className="text-sm text-muted-foreground">{c.empreendimento}</p></div>
            </div>
            <span className={"rounded-full px-3 py-1 text-xs font-semibold "+cores[c.modo]}>{rotulos[c.modo]}</span>
          </div>
          <p className="text-sm">{c.motivo || ("WhatsApp "+c.numero.replace(/^55(..)(.+)(....)$/, "+55 ($1) $2-$3")+" · Teste final "+c.piloto)}</p>
          <div role="group" aria-label={"Modo de "+c.nome} className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
            {(Object.keys(rotulos) as Modo[]).map(m=><Button key={m} size="sm" className="px-1 text-xs sm:text-sm"
              variant={m===c.modo?"secondary":"ghost"} aria-pressed={m===c.modo}
              disabled={bloqueado || (!!c.motivo && m!=="desativado")}
              onClick={()=>m!==c.modo && setPedido({alvo:c.id,modo:m})}>{rotulos[m]}</Button>)}
          </div>
        </Card>)}
      </section>
      <Card className="p-5"><h2 className="flex items-center gap-2 text-lg font-semibold"><History size={19}/> Histórico de alterações</h2>
        <p className="my-2 text-sm text-muted-foreground">{dados.historico.length?"Até 30 alterações recentes · Horário de Brasília":"Nenhuma alteração registrada."}</p>
        {dados.historico.map(h=><div key={h.revisao} className="flex flex-wrap justify-between gap-2 border-t py-3 text-sm">
          <strong>{nome(h.alvo)} · {rotulos[h.modo]}</strong><span className="break-all">{h.autor}</span>
          <time className="text-muted-foreground">{new Date(h.criado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"})}</time>
        </div>)}
      </Card>
    </>}
    <AlertDialog open={!!pedido} onOpenChange={aberto=>{if(!aberto && !ocupado)setPedido(undefined)}}>
      {pedido && <AlertDialogContent><AlertDialogHeader>
        <AlertDialogTitle>{pedido.alvo?nome(pedido.alvo)+" · "+rotulos[pedido.modo]:"Desativar todas as assistentes?"}</AlertDialogTitle>
        <AlertDialogDescription>{pedido.modo==="producao"?"A assistente poderá responder imediatamente a todos os clientes deste WhatsApp. Confirme somente após aprovação da diretoria.":
          pedido.modo==="teste"?"Somente o telefone autorizado para teste receberá respostas automáticas.":
          "O atendimento pela IA será interrompido. Os chamados humanos em andamento e os envios programados continuam."}</AlertDialogDescription>
      </AlertDialogHeader><AlertDialogFooter>
        <AlertDialogCancel disabled={ocupado}>Cancelar</AlertDialogCancel>
        <Button disabled={ocupado} variant={pedido.modo==="teste"?"default":"destructive"} onClick={()=>atualizar(pedido)}>
          {ocupado?"Salvando…":pedido.modo==="producao"?"Liberar para todos os clientes":"Confirmar alteração"}</Button>
      </AlertDialogFooter></AlertDialogContent>}
    </AlertDialog>
  </main>
}
