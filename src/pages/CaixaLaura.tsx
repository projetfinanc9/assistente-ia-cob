import { Paperclip, X } from "lucide-react";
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
  resolvida: "Resolvidas pelas assistentes",
  laura: "Com a assistente",
  encerrada: "Encerradas pela equipe",
} as const;
type Status = keyof typeof estados;
type Conversa = {
  assistente?: string;
  empreendimento_nome?: string;
  id: string;
  chamado_id?: string;
  revisao?: number;
  status: Status;
  empresa: number;
  telefone: string;
  responsavel: string | null;
  motivo: string | null;
  negociacao?: {
    nome: string; empreendimento: string; consulta: string; parcelas: string[];
    total: string; proposta?: string; data?: string; confirmada?: boolean;
  };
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

function lerPdf(arquivo: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const leitor = new FileReader();
    leitor.onerror = leitor.onabort = () => reject(new Error("Não foi possível ler o PDF."));
    leitor.onload = () => resolve(String(leitor.result).split(",")[1]);
    leitor.readAsDataURL(arquivo);
  });
}

export default function CaixaLaura({modo="piloto"}:{modo?:"piloto"|"bot"|"humano"}) {
  const email=useContext(Contexto)?.email || "Equipe Financeira";

  const [filtro, setFiltro] = useState<Status>(modo==="bot"?"resolvida":"aguardando");
  const [conversas, setConversas] = useState<Conversa[]>([]);
  const [atual, setAtual] = useState<Conversa | null>(null);
  const [pagina, setPagina] = useState(1);
  const [temProxima, setTemProxima] = useState(false);

  const [anexo, setAnexo] = useState<File | null>(null);
  const [mensagem, setMensagem] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [consultado, setConsultado] = useState(false);
  const [configuracao, setConfiguracao] = useState<"desconhecida" | "desativada" | "ativa">("desconhecida");
  const [erro, setErro] = useState("");
  const [assistentes, setAssistentes] = useState<{nome:string; empreendimento:string; com_numero:boolean}[]>([]);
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
      setAssistentes(config.assistentes ?? []);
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

  function escolher(arquivo?: File) {
    if (!arquivo) return;
    setAnexo(null);
    setErro("");
    if (!/\.pdf$/i.test(arquivo.name) || !arquivo.size || arquivo.size > 5 * 1024 * 1024) {
      setErro("Selecione um PDF de até 5 MB.");
      return;
    }
    setAnexo(arquivo);
  }

  async function agir(tipo: "atribuir" | "responder" | "encerrar" | "anexo", valor = "") {
    if (!atual || ocupado) return;
    if (tipo === "anexo") {
      if (!anexo) return;
      valor = anexo.name.slice(0,-4).replace(/[^a-zA-Z0-9À-ÿ ._()-]/g, "_").slice(0,116).trim() || "documento";
      valor += ".pdf";
      if (!previa && !window.confirm(`Enviar “${valor}” pelo WhatsApp para ${atual.telefone} (empresa ${atual.empresa})? Confira se o documento pertence a esse cliente.`)) return;
    }
    if (previa) {
      const conversa: Conversa = { ...atual };
      if (tipo === "atribuir") {
        conversa.responsavel = valor.trim();
        conversa.status = "em_atendimento";
      } else if (tipo === "encerrar") {
        conversa.status = "encerrada";
      } else {
        conversa.mensagens = [...conversa.mensagens, {
          autor: conversa.responsavel || "Equipe Financeira", texto: tipo === "anexo" ? "📎 " + valor : valor.trim(),
          data: new Date().toISOString(), status: "simulada",
        }];
        if (tipo === "anexo") setAnexo(null); else setMensagem("");
      }
      setFicticias(itens => itens.map(item => item.id === conversa.id ? conversa : item));
      setAtual(conversa);
      return;
    }
    setOcupado(true);
    setErro("");
    try {
      const dados = tipo === "anexo" && anexo
        ? { tipo, valor, pdf: await lerPdf(anexo), chamado_id: atual.chamado_id, revisao: atual.revisao }
        : { tipo, valor };
      const conversa: Conversa = await requisitar(`/${atual.id}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(dados),
      });
      setAtual(conversa);
      if (tipo === "anexo") {
        setAnexo(null);
        if (conversa.mensagens[conversa.mensagens.length - 1]?.status !== "aceita") setErro("Envio sem confirmação da Zenvia. Confira o WhatsApp antes de repetir.");
      }
      if(tipo!=="responder") void queryClient.invalidateQueries({queryKey:["indicadores-laura"]});
      if(tipo==="atribuir"){ await carregar("em_atendimento",1); return; }
      setConversas(itens => itens.flatMap(item => item.id !== conversa.id ? [item] :
        conversa.status === filtro ? [conversa] : []));
      if (tipo !== "anexo") setMensagem("");
    } catch (falha) {
      setErro(falha instanceof Error ? falha.message : "Não foi possível atualizar a conversa.");
    } finally {
      setOcupado(false);
    }
  }

  useEffect(() => { setAnexo(null); }, [atual?.id, atual?.chamado_id, atual?.status, previa]);

  function selecionar(conversa: Conversa) {
    setErro("");
    setAtual(conversa);

    setMensagem("");
  }

  useEffect(()=>{
    if(!previa) void carregar(filtro, pagina);
  },[previa]);
  useEffect(()=>{
    if(previa || !consultado || ocupado || mensagem || anexo) return;
    const timer=window.setInterval(()=>{if(!document.hidden) void carregar(filtro,pagina)},30000);
    return ()=>window.clearInterval(timer);
  },[previa,consultado,ocupado,mensagem,anexo,filtro,pagina]);
  const titulo=modo==="bot"?"Chatbot":"Atendimento comercial";
  return <section className={modo==="piloto"?"space-y-4":"mx-auto max-w-7xl space-y-5 p-5 md:p-9"} aria-busy={ocupado}>
    {modo!=="piloto" && <header className="flex flex-wrap items-center justify-between gap-4">
      <div><h1 className="text-3xl font-bold tracking-tight">{titulo}</h1>
        <p className="mt-2 text-sm text-muted-foreground">{modo==="bot"?"Conversas finalizadas pelas assistentes sem intervenção da equipe.":"Chamados transferidos pelas assistentes para a equipe comercial."}</p></div>
      <Button variant="outline" disabled={ocupado} onClick={()=>carregar(filtro,pagina)}>{ocupado?"Consultando…":"Atualizar"}</Button>
    </header>}
    {modo==="bot" && assistentes.length > 0 && <section aria-label="Assistentes por empreendimento" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {assistentes.map(a=><div key={a.empreendimento} className="flex items-center gap-3 rounded-xl border bg-card p-4">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-accent font-semibold text-accent-foreground">{a.nome[0]}</span>
        <div><h2 className="font-semibold">{a.nome}</h2><p className="text-sm text-muted-foreground">{a.empreendimento}</p>
          {!a.com_numero && <p className="mt-1 text-xs font-medium">WhatsApp sem vínculo</p>}
        </div>
      </div>)}
    </section>}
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
            {conversa.assistente && <span className="text-xs font-medium">{conversa.assistente} · {conversa.empreendimento_nome}</span>}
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
          {atual.assistente && <p className="text-sm">{atual.assistente} · {atual.empreendimento_nome}</p>}
          <p className="text-sm text-muted-foreground">{estados[atual.status]}{atual.responsavel && ` · ${atual.responsavel}`}</p>
          {atual.motivo && <p className="text-sm">{atual.motivo}</p>}
        </header>
        {atual.negociacao && (
          <section aria-label="Resumo da renegociação" className="space-y-3 rounded-lg border border-primary/30 bg-muted/50 p-4 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">Renegociação · {atual.negociacao.empreendimento}</h3>
              {atual.chamado_id && <span className="text-xs">Protocolo #{atual.chamado_id.slice(0, 8).toUpperCase()}</span>}
            </div>
            <p className="break-words">{atual.negociacao.nome}</p>
            <details>
              <summary className="cursor-pointer">
                <strong>{atual.negociacao.total}</strong> em atraso · {atual.negociacao.parcelas.length} parcela(s) em {atual.negociacao.consulta}
              </summary>
              <ul className="mt-2 max-h-40 overflow-auto tabular-nums">
                {atual.negociacao.parcelas.map((linha, i) => <li key={i}>{linha}</li>)}
              </ul>
            </details>
            <dl className="grid gap-3 lg:grid-cols-2">
              <div className="min-w-0"><dt className="font-medium">Proposta do cliente</dt>
                <dd className="whitespace-pre-wrap break-words">{atual.negociacao.proposta || "Não informada"}</dd></div>
              <div className="min-w-0"><dt className="font-medium">Primeiro pagamento</dt>
                <dd className="whitespace-pre-wrap break-words">{atual.negociacao.data || "A definir"}</dd></div>
            </dl>
            <p className="text-xs">{atual.negociacao.confirmada
              ? "O cliente confirmou o envio para análise. As condições dependem do Financeiro."
              : "O cliente não confirmou a proposta. Confira a conversa antes de prosseguir."}</p>
          </section>
        )}
        <ol aria-label="Histórico da conversa" className="max-h-96 space-y-2 overflow-auto">
          {atual.mensagens.map((item, indice) => <li key={indice} className={item.autor==="Cliente"?"mr-auto max-w-[85%] rounded-xl bg-muted p-3":"ml-auto max-w-[85%] rounded-xl bg-accent p-3"}>
            <p className="text-xs text-muted-foreground">{item.autor} · {horario.format(new Date(item.data))}{item.status && ` · ${item.status}`}</p>
            <p className="mt-1 whitespace-pre-wrap break-words text-sm">{item.texto}</p>
          </li>)}
        </ol>
        {humano && <>
          {!atual.responsavel && <Button disabled={ocupado} onClick={()=>agir("atribuir",email)}>Assumir atendimento</Button>}
          {atual.status === "em_atendimento" && (previa || atual.responsavel === email) && (
            <div className="space-y-2 rounded-lg border p-3">
              <div className="flex flex-wrap items-center gap-2">
                <input id="laura-pdf" type="file" hidden accept=".pdf,application/pdf" disabled={ocupado}
                  onChange={e => { escolher(e.currentTarget.files?.[0]); e.currentTarget.value = ""; }} />
                <Button type="button" variant="outline" disabled={ocupado}
                  onClick={() => document.getElementById("laura-pdf")?.click()}>
                  <Paperclip className="mr-2 h-4 w-4" />{anexo ? "Trocar PDF" : "Anexar PDF"}
                </Button>
                <span className="text-xs text-muted-foreground">Até 5 MB · envio separado do texto</span>
              </div>
              {anexo && <div className="flex flex-wrap items-center gap-2" role="status">
                <span className="min-w-0 flex-1 break-all text-sm">{anexo.name} · {Math.ceil(anexo.size / 1024)} KB</span>
                <Button type="button" variant="ghost" size="icon" aria-label="Remover PDF" disabled={ocupado} onClick={() => setAnexo(null)}><X className="h-4 w-4" /></Button>
                <Button type="button" disabled={ocupado} onClick={() => agir("anexo")}>{previa ? "Simular envio de PDF" : "Enviar PDF"}</Button>
              </div>}
            </div>
          )}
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
