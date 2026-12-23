import {useEffect,useState} from "react";
import {Link} from "react-router-dom";
import {ShieldBan,Search,History} from "lucide-react";
import {apiFetch,base} from "@/acesso";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Card} from "@/components/ui/card";
import {Dialog,DialogContent,DialogTitle,DialogDescription} from "@/components/ui/dialog";

type Cliente={cliente:number;nome:string;final?:string;revisao?:number};
type Registro=Cliente & {motivo:string;observacao:string;autor:string;criado_em:string;ate:string|null;ativo:boolean};
type Painel={ativos:Registro[];historico:Registro[];motivos:string[]};

async function consultar(path="",body?:object){
  const r=await apiFetch(base+"/bloqueios"+path,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
  const data=await r.json();
  if(!r.ok)throw new Error(typeof data.detail==="string"?data.detail:"Confira os dados e tente novamente.");
  return data;
}

export default function Bloqueios(){
  const [dados,setDados]=useState<Painel>();
  const [termo,setTermo]=useState("");
  const [lista,setLista]=useState<Cliente[]>();
  const [alvo,setAlvo]=useState<Cliente>();
  const [motivo,setMotivo]=useState("");
  const [ate,setAte]=useState("");
  const [obs,setObs]=useState("");
  const [erro,setErro]=useState("");
  const [aviso,setAviso]=useState("");
  const [busy,setBusy]=useState(false);
  const [filtro,setFiltro]=useState("");
  const liberar=!!alvo?.revisao;
  async function executar(fn:()=>Promise<void>){
    setBusy(true);setErro("");setAviso("");
    try{await fn()}catch(e){setErro(e instanceof Error?e.message:"Falha de conexão. Atualize a lista.")}
    finally{setBusy(false)}
  }
  const carregar=()=>executar(async()=>setDados(await consultar()));
  useEffect(()=>{void carregar()},[]);
  function abrir(c:Cliente){
    setErro("");setAlvo(c);setObs("");setAte("");setMotivo(dados?.motivos[0]||"");
  }
  function salvar(){
    if(!alvo)return;
    void executar(async()=>{
      await consultar("",{cliente:alvo.cliente,ativo:!liberar,revisao:alvo.revisao||0,motivo,observacao:obs,ate:ate||null});
      setAlvo(undefined);setTermo("");setLista(undefined);setFiltro("");setDados(undefined);
      setAviso(liberar?"Desbloqueio registrado.":"Bloqueio registrado em todos os empreendimentos.");
      setDados(await consultar());
    });
  }
  return <main className="mx-auto max-w-5xl space-y-5 p-4 md:p-7">
    <Link to="/settings" className="text-sm text-muted-foreground">← Configurações</Link>
    <header className="flex items-center gap-3"><ShieldBan className="text-primary" size={30}/>
      <h1 className="text-3xl font-bold">Bloqueio de cobranças</h1></header>
    <p className="rounded-lg bg-accent p-4 text-sm text-accent-foreground">O bloqueio vale para todos os empreendimentos, inclusive nos envios já agendados. A equipe poderá continuar o atendimento humano.</p>
    {aviso&&<p role="status">{aviso}</p>}
    {erro&&!alvo&&<p role="alert">{erro}</p>}
    <Card className="space-y-4 p-5">
      <h2 className="text-lg font-semibold">Localizar cliente no Sienge</h2>
      <form className="flex flex-wrap gap-2" onSubmit={e=>{e.preventDefault();setLista(undefined);void executar(async()=>setLista(await consultar("/buscar",{termo:termo.trim()})))}}>
        <Input className="min-w-48 flex-1" aria-label="Cliente" placeholder="Nome, CPF, CNPJ ou código do Sienge" autoComplete="off" maxLength={100}
          value={termo} onChange={e=>{setTermo(e.target.value);setLista(undefined)}} disabled={busy}/>
        <Button disabled={busy||!termo.trim()||!dados}><Search size={16}/> Buscar</Button>
      </form>
      {lista?.length===0&&<p>Nenhum cadastro encontrado. Confira o código no Sienge.</p>}
      {lista?.map(c=><div key={c.cliente} className="flex flex-wrap items-center justify-between gap-2 border-t pt-3">
        <span>{c.nome} · #{c.cliente} {c.final&&"· Documento final "+c.final}</span>
        {dados?.ativos.some(b=>b.cliente===c.cliente)?<strong>Já bloqueado</strong>:<Button disabled={busy} variant="outline" onClick={()=>abrir(c)}>Bloquear</Button>}
      </div>)}
    </Card>
    <Card className="space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-semibold">Bloqueios ativos · {dados?.ativos.length??"…"}</h2>
        <Button variant="outline" disabled={busy} onClick={carregar}>Atualizar</Button></div>
      {!!dados?.ativos.length&&<Input placeholder="Filtrar por nome ou código" aria-label="Filtrar bloqueios" value={filtro} onChange={e=>setFiltro(e.target.value)}/>}
      {dados?.ativos.length===0&&<p className="text-muted-foreground">Nenhum cliente bloqueado.</p>}
      {dados?.ativos.filter(c=>(c.nome+" "+c.cliente).toLowerCase().includes(filtro.toLowerCase())).map(c=>
        <div key={c.cliente} className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
          <div><strong>{c.nome} · #{c.cliente}</strong><p className="text-sm">{c.motivo} · {c.ate?"Até "+c.ate.split("-").reverse().join("/"):"Sem prazo"}</p>
            <p className="break-all text-sm text-muted-foreground">{c.observacao}</p></div>
          <Button variant="outline" disabled={busy} onClick={()=>abrir(c)}>Desbloquear</Button>
        </div>)}
    </Card>
    <Card className="space-y-3 p-5"><h2 className="flex items-center gap-2 text-lg font-semibold"><History size={18}/> Histórico de alterações</h2>
      <p className="text-sm text-muted-foreground">Até 50 registros recentes · Horário de Brasília</p>
      {dados?.historico.map(h=><div className="border-t pt-3 text-sm" key={h.cliente+"-"+h.revisao}>
        <strong>{h.nome} · #{h.cliente} · {h.ativo?"Bloqueio · "+h.motivo:"Desbloqueio"}</strong>
        {h.ate&&" · Até "+h.ate.split("-").reverse().join("/")}
        <p className="break-all">{h.observacao}</p>
        <p className="text-muted-foreground">{h.autor} · {new Date(h.criado_em).toLocaleString("pt-BR",{timeZone:"America/Sao_Paulo"})}</p>
      </div>)}
    </Card>
    <Dialog open={!!alvo} onOpenChange={v=>{if(!v&&!busy){setAlvo(undefined);setErro("")}}}>
      <DialogContent><DialogTitle>{liberar?"Desbloquear":"Bloquear"} {alvo?.nome} · #{alvo?.cliente}</DialogTitle>
        <DialogDescription>{liberar?"Os envios poderão ser retomados em todos os empreendimentos.":"Todos os empreendimentos serão afetados. Confira o código do titular."}</DialogDescription>
        {!liberar&&<>
          <label>Motivo<select className="mt-1 w-full rounded-md border bg-background p-2" value={motivo} onChange={e=>setMotivo(e.target.value)}>
            {dados?.motivos.map(m=><option key={m}>{m}</option>)}</select></label>
          <label>Bloquear até o fim do dia (opcional)<Input type="date" value={ate} onChange={e=>setAte(e.target.value)}/>
            <span className="text-xs text-muted-foreground">Deixe em branco para manter até a liberação manual.</span></label>
        </>}
        <label>{liberar?"Justificativa do desbloqueio":"Observação interna"}
          <textarea className="mt-1 w-full rounded-md border bg-background p-2" maxLength={500} placeholder="Evite incluir documentos ou detalhes do processo." value={obs} onChange={e=>setObs(e.target.value)}/></label>
        {erro&&<p role="alert">{erro}</p>}
        <div className="flex justify-end gap-2"><Button variant="outline" disabled={busy} onClick={()=>{setAlvo(undefined);setErro("")}}>Cancelar</Button>
          <Button variant="destructive" disabled={busy||((liberar||motivo==="Outros")&&!obs.trim())} onClick={salvar}>
            {busy?"Salvando…":liberar?"Confirmar desbloqueio":"Confirmar bloqueio"}</Button></div>
      </DialogContent>
    </Dialog>
  </main>
}
