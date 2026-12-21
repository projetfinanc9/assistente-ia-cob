import {apiFinanceiro} from "@/ambiente";
import { apiFetch, queryClient } from "@/acesso";
import {Contexto} from "@/acesso";
import { useContext, useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const endpoint = `${apiFinanceiro}/zenvia/cobranca-manual/laura/atendimentos`;
const estados = {
  aguardando: "Aguardando atendente",
  em_atendimento: "Em atendimento",
  resolvida: "Resolvidas pela Laura",
  laura: "Com a Laura",
  encerrada: "Encerradas pela equipe",
} as const;
type Status = keyof typeof estados;
type Conversa = {
  id: string;
  status: Status;
  empresa: number;
  telefone: string;
  responsavel: string | null;
  motivo: string | null;
  atualizado_em: string;
  mensagens: { autor: string; texto: string; data: string; status?: string }[];
};
const horario = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short", timeStyle: "short", timeZone: "America/Sao_Paulo",
});

const dataExemplo = "2026-12-17T13:30:00-03:00";
const exemplos: Conversa[] = [
  {
    id: "exemplo-boleto", status: "aguardando", empresa: 58, telefone: "Cliente de teste · Flores",
    responsavel: null, motivo: "Solicitação de segunda via", atualizado_em: dataExemplo,
    mensagens: [
      { autor: "Cliente", texto: "Oi, pode me mandar a segunda via do boleto?", data: dataExemplo },
      { autor: "Laura", texto: "Vou encaminhar sua conversa para a equipe do Financeiro.", data: dataExemplo },
    ],
  },
  {
    id: "exemplo-negociacao", status: "em_atendimento", empresa: 58, telefone: "Cliente de teste · Mangueiras",
    responsavel: "Equipe Financeira", motivo: "Solicitação de negociação", atualizado_em: dataExemplo,
    mensagens: [
      { autor: "Cliente", texto: "Gostaria de negociar as parcelas em atraso.", data: dataExemplo },
      { autor: "Laura", texto: "Vou encaminhar seu pedido para o Financeiro.", data: dataExemplo },
    ],
  },
  {
    id: "exemplo-vencimento", status: "resolvida", empresa: 58, telefone: "Cliente de teste · Orquídeas",
    responsavel: null, motivo: null, atualizado_em: dataExemplo,
    mensagens: [
      { autor: "Cliente", texto: "Quando vence a próxima parcela?", data: dataExemplo },
      { autor: "Laura", texto: "No exemplo, sua próxima parcela vence dia 20.", data: dataExemplo },
    ],
  },
];

export default function CaixaLaura({modo="piloto"}:{modo?:"piloto"|"bot"|"humano"}) {
  const email=useContext(Contexto)?.email || "Equipe Financeira";

  const [filtro, setFiltro] = useState<Status>(modo==="bot"?"resolvida":"aguardando");
  const [conversas, setConversas] = useState<Conversa[]>([]);
  const [atual, setAtual] = useState<Conversa | null>(null);
  const [pagina, setPagina] = useState(1);
  const [temProxima, setTemProxima] = useState(false);

  const [mensagem, setMensagem] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [consultado, setConsultado] = useState(false);
  const [configuracao, setConfiguracao] = useState<"desconhecida" | "desativada" | "ativa">("desconhecida");
  const [erro, setErro] = useState("");
  const [previa, setPrevia] = useState(modo==="piloto");
  const [ficticias, setFicticias] = useState(exemplos);
  const lista = previa ? ficticias.filter(item => item.status === filtro) : conversas;
  const humano = atual?.status === "aguardando" || atual?.status === "em_atendimento";

  async function requisitar(rota: string, opcoes: RequestInit = {}) {
    const resposta = await apiFetch(endpoint + rota, {
      ...opcoes,

      cache: "no-store",
    });
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(typeof dados.detail === "string" ? dados.detail : "Não foi possível consultar o atendimento.");
    return dados;
  }

  async function carregar(status: Status, numero: number) {
    setOcupado(true);
    setErro("");
    try {
      const config = await requisitar("/configuracao");
      setConfiguracao(config.ativa ? "ativa" : "desativada");
      if (!config.ativa) {setConsultado(false);setAtual(null);return;}
      const dados = await requisitar(`?status=${status}&pagina=${numero}`);
      setConversas(dados.conversas);
      setTemProxima(dados.tem_proxima);
      if(status!==filtro || numero!==pagina) setMensagem("");
      setFiltro(status);
      setPagina(numero);
      setConsultado(true);
      setAtual(anterior => dados.conversas.find((item: Conversa) => item.id === anterior?.id) ?? null);
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : "Não foi possível carregar a caixa.");
    } finally {
      setOcupado(false);
    }
  }

  async function agir(tipo: "atribuir" | "responder" | "encerrar", valor = "") {
    if (!atual || ocupado) return;
    if (previa) {
      const conversa: Conversa = { ...atual };
      if (tipo === "atribuir") {
        conversa.responsavel = valor.trim();
        conversa.status = "em_atendimento";
      } else if (tipo === "encerrar") {
        conversa.status = "encerrada";
      } else {
        conversa.mensagens = [...conversa.mensagens, {
          autor: conversa.responsavel || "Equipe Financeira", texto: valor.trim(),
          data: new Date().toISOString(), status: "simulada",
        }];
        setMensagem("");
      }
      setFicticias(itens => itens.map(item => item.id === conversa.id ? conversa : item));
      setAtual(conversa);
      return;
    }
    setOcupado(true);
    setErro("");
    try {
      const conversa: Conversa = await requisitar(`/${atual.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tipo, valor }),
      });
      setAtual(conversa);
      if(tipo!=="responder") void queryClient.invalidateQueries({queryKey:["indicadores-laura"]});
      if(tipo==="atribuir"){ await carregar("em_atendimento",1); return; }
      setConversas(itens => itens.flatMap(item => item.id !== conversa.id ? [item] :
        conversa.status === filtro ? [conversa] : []));
      setMensagem("");
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : "Não foi possível atualizar a conversa.");
    } finally {
      setOcupado(false);
    }
  }

  function selecionar(conversa: Conversa) {
    setAtual(conversa);

    setMensagem("");
  }

  useEffect(()=>{
    if(!previa) void carregar(filtro, pagina);
  },[previa]);
  useEffect(()=>{
    if(previa || !consultado || ocupado || mensagem) return;
    const timer=window.setInterval(()=>{if(!document.hidden) void carregar(filtro,pagina)},30000);
    return ()=>window.clearInterval(timer);
  },[previa,consultado,ocupado,mensagem,filtro,pagina]);
  const titulo=modo==="bot"?"Chatbot":"Atendimento comercial";
  return <section className={modo==="piloto"?"space-y-4":"mx-auto max-w-7xl space-y-5 p-5 md:p-9"} aria-busy={ocupado}>
    {modo!=="piloto" && <header className="flex flex-wrap items-center justify-between gap-4">
      <div><h1 className="text-3xl font-bold tracking-tight">{titulo}</h1>
        <p className="mt-2 text-sm text-muted-foreground">{modo==="bot"?"Conversas finalizadas pela Laura sem intervenção da equipe.":"Chamados transferidos pela Laura para a equipe comercial."}</p></div>
      <Button variant="outline" disabled={ocupado} onClick={()=>carregar(filtro,pagina)}>{ocupado?"Consultando…":"Atualizar"}</Button>
    </header>}
    {modo==="piloto" && <Button variant="outline" onClick={()=>{setAtual(null);setPrevia(!previa)}}>{previa?"Prévia fictícia · abrir piloto":"Voltar à prévia"}</Button>}
    {configuracao === "desativada" && <p role="status" className="rounded-md border p-3 text-sm">
      Caixa de atendimento desativada. A configuração está pronta para o piloto.
    </p>}
    {erro && <p role="alert" className="text-sm text-destructive">{erro}</p>}
    {(previa || consultado) && <div className="grid gap-4 md:grid-cols-[minmax(220px,1fr)_2fr]">
      <aside aria-label="Conversas" className="space-y-3 rounded-xl border bg-card p-4">
        <Label htmlFor="laura-status">Situação</Label>
        <select id="laura-status" value={filtro} disabled={ocupado} className="w-full rounded-md border bg-background p-2 text-sm"
          onChange={e => {
            const status = e.target.value as Status;
            if (previa) {
              setMensagem("");
              setFiltro(status);
              setAtual(null);
            } else {
              void carregar(status, 1);
            }
          }}>
          {Object.entries(estados).filter(([id])=>modo==="piloto" || (modo==="bot"?id==="resolvida":["aguardando","em_atendimento","encerrada"].includes(id))).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
        </select>
        {lista.length ? <ul className="space-y-1">{lista.map(conversa => <li key={conversa.id}>
          <Button type="button" variant={atual?.id === conversa.id ? "secondary" : "ghost"}
            className="h-auto w-full flex-col items-start whitespace-normal px-2 py-2 text-left" disabled={ocupado}
            onClick={() => selecionar(conversa)}>
            <span>{conversa.telefone} · Empresa {conversa.empresa}</span>
            <span className="text-xs text-muted-foreground">{conversa.responsavel || conversa.motivo || horario.format(new Date(conversa.atualizado_em))}</span>
          </Button>
        </li>)}</ul> : <p className="text-sm text-muted-foreground">Nenhuma conversa nesta situação.</p>}
        {!previa && (pagina > 1 || temProxima) && <div className="flex items-center justify-between gap-1">
          <Button size="sm" variant="outline" disabled={ocupado || pagina === 1} onClick={() => carregar(filtro, pagina - 1)}>Anterior</Button>
          <span className="text-xs">Página {pagina}</span>
          <Button size="sm" variant="outline" disabled={ocupado || !temProxima} onClick={() => carregar(filtro, pagina + 1)}>Próxima</Button>
        </div>}
      </aside>
      {!atual && <div className="hidden min-h-72 place-items-center rounded-xl border border-dashed text-sm text-muted-foreground md:grid">Selecione uma conversa para ver as mensagens</div>}
      {atual && <article className="min-w-0 space-y-4 rounded-xl border bg-card p-5">
        <header>
          <h2 className="font-semibold">{atual.telefone} · Empresa {atual.empresa}</h2>
          <p className="text-sm text-muted-foreground">{estados[atual.status]}{atual.responsavel && ` · ${atual.responsavel}`}</p>
          {atual.motivo && <p className="text-sm">{atual.motivo}</p>}
        </header>
        <ol aria-label="Histórico da conversa" className="max-h-96 space-y-2 overflow-auto">
          {atual.mensagens.map((item, indice) => <li key={indice} className={item.autor==="Cliente"?"mr-auto max-w-[85%] rounded-xl bg-muted p-3":"ml-auto max-w-[85%] rounded-xl bg-accent p-3"}>
            <p className="text-xs text-muted-foreground">{item.autor} · {horario.format(new Date(item.data))}{item.status && ` · ${item.status}`}</p>
            <p className="mt-1 whitespace-pre-wrap break-words text-sm">{item.texto}</p>
          </li>)}
        </ol>
        {humano && <>
          {!atual.responsavel && <Button disabled={ocupado} onClick={()=>agir("atribuir",email)}>Assumir atendimento</Button>}
          <form onSubmit={e => { e.preventDefault(); void agir("responder", mensagem); }} className="space-y-2">
            <Label htmlFor="laura-resposta">Resposta pelo WhatsApp</Label>
            <Textarea id="laura-resposta" maxLength={1000} value={mensagem} disabled={ocupado || !atual.responsavel} onChange={e => setMensagem(e.target.value)} />
            <Button disabled={ocupado || !atual.responsavel || !mensagem.trim()}>{previa ? "Simular resposta" : "Enviar resposta"}</Button>
          </form>
          <Button variant="outline" disabled={ocupado} onClick={() => agir("encerrar")}>Encerrar conversa</Button>
        </>}
      </article>}
    </div>}
  </section>;
}
