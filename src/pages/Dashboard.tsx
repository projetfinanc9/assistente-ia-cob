import {apiFinanceiro} from "@/ambiente";
import { apiFetch } from "@/acesso";
import { AtendimentoHoje, useIndicadores } from "@/Indicadores";
import {usePerfil} from "@/acesso";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, CalendarDays, CircleAlert, MessageCircle, Paperclip, Send } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

const API_URL = apiFinanceiro;
const FUSO = "America/Sao_Paulo";
const EVENTOS_POR_PAGINA = 6;
const numero = new Intl.NumberFormat("pt-BR");
const diaLongo = new Intl.DateTimeFormat("pt-BR", { dateStyle: "long", timeZone: FUSO });
const diaCurto = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "short", timeZone: FUSO });
const dataHora = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short", timeZone: FUSO });
const hora = new Intl.DateTimeFormat("pt-BR", { timeStyle: "short", timeZone: FUSO });

type Resumo = {
  tentativas: number;
  aceitas: number;
  com_resposta: number;
  avisos_aceitos: number;
};

const statusEnvio = {
  aceito: "Aceito pela Zenvia",
  recusado: "Recusado pela Zenvia",
  incerto: "Sem confirmação",
  processando: "Em processamento",
};

type Evento = {
  id: string;
  data: string;
  empresa: string | null;
  modelo: string | null;
  cliente: string;
  mensagem: string | null;
  tem_boleto: boolean;
  criado_por?: string;
  agendado?: boolean;
} & ({ tipo: "envio"; status: keyof typeof statusEnvio } | { tipo: "resposta"; resposta: string | null });

type Painel = {
  hoje: string;
  tentativas: number;
  aceitas: number;
  respostas: number;
  agendamentos: number;
  atividade: Evento[];
  proximos: {
    id: string;
    agendado_em: string;
    quantidade: number;
    nome_modelo: string;
    empresa: string | null;
  }[];
};

const indicadoresPeriodo = [
  ["tentativas", "Tentativas registradas"],
  ["aceitas", "Aceitas pela Zenvia"],
  ["com_resposta", "Cobranças com resposta"],
  ["avisos_aceitos", "Respostas automáticas aceitas"],
] as const;

const destaqueLaranja = "bg-primary/10 text-primary";
const destaqueAzul = "bg-accent text-accent-foreground";
const destaqueVerde = "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200";

function LinhaAtividade({ evento, hoje }: { evento: Evento; hoje: string }) {
  const recebido = evento.tipo === "resposta";
  const status = recebido ? "Respondida" : statusEnvio[evento.status];
  const Icone = recebido ? MessageCircle : evento.status === "recusado" ? CircleAlert : Send;
  const titulo = recebido ? "Resposta recebida" : evento.modelo || "Envio de cobrança";
  const instante = new Date(evento.data);
  const dataLocal = new Intl.DateTimeFormat("sv-SE", { timeZone: FUSO }).format(instante);
  return (
    <li>
      <Sheet>
        <SheetTrigger asChild>
          <button type="button" className="grid w-full grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 gap-y-1 px-4 py-3 text-left transition-colors hover:bg-muted/50 focus-visible:outline focus-visible:-outline-offset-2 focus-visible:outline-secondary sm:grid-cols-[auto_minmax(0,1fr)_auto] sm:px-5">
            <span className={`row-span-2 grid size-8 place-items-center self-start rounded-lg sm:row-span-1 sm:size-9 sm:self-center ${recebido ? destaqueVerde : destaqueLaranja}`}>
              <Icone className="size-4" aria-hidden="true" />
            </span>
            <span className="min-w-0">
              <span className="block break-words text-sm font-semibold">{titulo}</span>
              <span className="block break-words text-sm text-muted-foreground">{evento.empresa || evento.cliente}</span>
            </span>
            <span className="flex flex-wrap items-center gap-2 sm:flex-col sm:items-end sm:gap-1">
              <Badge variant={!recebido && evento.status === "recusado" ? "destructive" : "outline"}
                className={recebido ? `border-transparent ${destaqueVerde}` : undefined}>{status}</Badge>
              <time dateTime={evento.data} className="whitespace-nowrap text-xs tabular-nums text-muted-foreground">
                {dataLocal === hoje ? hora.format(instante) : dataHora.format(instante)}
              </time>
            </span>
          </button>
        </SheetTrigger>
        <SheetContent className="flex h-[100dvh] w-full flex-col gap-0 p-0 sm:max-w-lg">
          <SheetHeader className="shrink-0 border-b p-5 pr-12 text-left">
            <SheetTitle>{titulo}</SheetTitle>
            <SheetDescription>{[evento.empresa, evento.cliente, dataHora.format(instante)].filter(Boolean).join(" · ")}</SheetDescription>
          </SheetHeader>
          <dl className="min-h-0 space-y-4 overflow-auto p-5 text-sm">
            <div>
              <dt className="font-semibold">Status</dt>
              <dd>{status}</dd>
            </div>
            {recebido && (
              <div className="rounded-lg border bg-muted/40 p-3">
                <dt className="mb-1 font-semibold">Resposta do cliente</dt>
                <dd className="whitespace-pre-wrap break-words">{evento.resposta || "Mensagem sem texto"}</dd>
              </div>
            )}
            <div>
              <dt className="mb-1 font-semibold">{evento.agendado?"Agendado por":"Envio confirmado por"}</dt>
              <dd className="mb-4 break-all">{evento.criado_por || "Sem registro"}</dd>
              <dt className="mb-1 font-semibold">Mensagem de cobrança</dt>
              <dd className="whitespace-pre-wrap break-words">{evento.mensagem || "Texto da mensagem indisponível"}</dd>
            </div>
            {evento.tem_boleto && (
              <div className="flex items-center gap-2">
                <dt><Paperclip className="size-4" aria-hidden="true" /><span className="sr-only">Anexo</span></dt>
                <dd>Boleto PDF</dd>
              </div>
            )}
          </dl>
        </SheetContent>
      </Sheet>
    </li>
  );
}

const Dashboard = () => {
  const {email,pode}=usePerfil();
  const [bloqueios,setBloqueios]=useState<number|null>(null);
  const admin=pode("admin");
  useEffect(()=>{
    if(admin) apiFetch(API_URL+"/bloqueios/total").then(async r=>{
      if(r.ok) setBloqueios((await r.json()).total);
    }).catch(()=>setBloqueios(null));
  },[admin]);
  const {refetch}=useIndicadores();
  const nome=email.split(/[.@_-]/)[0] || "equipe";
  useEffect(()=>{void consultar("atividade")},[]);
  const [painel, setPainel] = useState<Painel | null>(null);
  const [resumo, setResumo] = useState<Resumo | null>(null);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState("");
  const [filtro, setFiltro] = useState("tudo");
  const [pagina, setPagina] = useState(1);

  async function consultar(tipo: "atividade" | "periodo", inicio = "", fim = "") {
    if (carregando) return;
    if (inicio && fim && inicio > fim) {
      setErro("A data inicial deve ser anterior ou igual à final.");
      return;
    }
    setCarregando(true);
    setErro("");
    try {
      const parametros = new URLSearchParams();
      if (inicio) parametros.set("inicio", inicio);
      if (fim) parametros.set("fim", fim);
      const rota = tipo === "atividade" ? "dashboard/atividade" : `dashboard?${parametros}`;
      const resposta = await apiFetch(`${API_URL}/zenvia/cobranca-manual/${rota}`, {

        cache: "no-store",
      });
      if (resposta.status === 401) {
        setPainel(null);
        setResumo(null);

        setErro("Sessão expirada. Entre novamente.");
        return;
      }
      if (!resposta.ok) throw new Error();
      if (tipo === "atividade") {
        setPainel(await resposta.json());
        setPagina(1);
      } else {
        setResumo(await resposta.json());
      }
    } catch {
      setErro(tipo === "atividade"
        ? "Não foi possível consultar a atividade de cobranças. Tente novamente."
        : "Não foi possível consultar os indicadores do período. Tente novamente.");
    } finally {
      setCarregando(false);
    }
  }

  function consultarPeriodo(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const dados = new FormData(event.currentTarget);
    void consultar("periodo", String(dados.get("inicio") ?? ""), String(dados.get("fim") ?? ""));
  }

  const indicadores = [
    { titulo: "Envios de hoje", qtd: painel?.tentativas, detalhe: painel && `${numero.format(painel.aceitas)} aceitos pela Zenvia`, Icone: Send, cor: destaqueLaranja },
    { titulo: "Agendamentos", qtd: painel?.agendamentos, detalhe: painel && "Lotes aguardando envio", Icone: CalendarDays, cor: destaqueAzul },
    { titulo: "Respostas recebidas", qtd: painel?.respostas, detalhe: painel && "Hoje, no horário de Brasília", Icone: MessageCircle, cor: destaqueVerde },
    { titulo: "Taxa de aceitação", qtd: painel?.tentativas ? Math.round(100*painel.aceitas/painel.tentativas) : undefined, detalhe: "Envios aceitos pela Zenvia", Icone: Send, cor: destaqueAzul },
  ];
  const eventos = (painel?.atividade ?? [])
    .filter(item => filtro === "tudo" || filtro === item.tipo)
    .sort((a, b) => Date.parse(b.data) - Date.parse(a.data));
  const totalPaginas = Math.ceil(eventos.length / EVENTOS_POR_PAGINA);
  const inicioPagina = (pagina - 1) * EVENTOS_POR_PAGINA;
  const eventosDaPagina = eventos.slice(inicioPagina, inicioPagina + EVENTOS_POR_PAGINA);

  return (
    <section className="mx-auto max-w-[1450px] space-y-5 px-4 py-6 md:px-8 lg:px-10" aria-busy={carregando}>
      <header className="space-y-5">
        <div className="flex items-center justify-between border-b pb-3 text-sm text-muted-foreground">
          <time className="flex items-center gap-2" dateTime={painel?.hoje}>
            <CalendarDays className="size-4" aria-hidden="true" />
            {diaLongo.format(painel ? new Date(`${painel.hoje}T12:00:00-03:00`) : new Date())}
          </time>
          <Button size="sm" variant="ghost" disabled={carregando} onClick={()=>{void consultar("atividade"); void refetch()}}>
            <RefreshCw className="mr-2 size-4"/>{carregando?"Consultando…":"Atualizar"}
          </Button>
        </div>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold tracking-tight lg:text-4xl">Olá, {nome[0]?.toUpperCase()+nome.slice(1)}!</h1>
            <p className="mt-1 text-muted-foreground">Acompanhe envios, agendamentos e respostas pelo WhatsApp.</p>
            {admin && <Link className="mt-2 inline-block text-sm font-medium underline" to="/bloqueios">
              Bloqueios de cobrança ativos · {bloqueios ?? "Consultar"}
            </Link>}
          </div>
          <div className="flex flex-wrap gap-2">
            {pode("atendimento") && <Button asChild variant="outline"><Link to="/atendimento"><MessageCircle className="mr-2 size-4"/>Atendimentos</Link></Button>}
            {pode("envios") && <><Button asChild variant="outline"><Link to="/inadimplencia">Inadimplência</Link></Button>
            <Button asChild><Link to="/cobranca-config"><Send className="mr-2 size-4" aria-hidden="true" />Lembretes</Link></Button></>}
          </div>
        </div>
      </header>

      {erro && <p className="text-sm text-destructive" role="alert">{erro}</p>}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Indicadores de cobrança">
        {indicadores.map(({ titulo, qtd, detalhe, Icone, cor }) => (
          <Card key={titulo} className="rounded-xl">
            <CardHeader className="flex flex-row items-center gap-2.5 space-y-0 px-4 pb-2 pt-4 sm:px-5">
              <span className={`grid size-9 shrink-0 place-items-center rounded-lg ${cor}`}>
                <Icone className="size-5" aria-hidden="true" />
              </span>
              <CardTitle className="text-base font-semibold">{titulo}</CardTitle>
            </CardHeader>
            <CardContent className="px-4 pb-4 sm:px-5">
              <p className="text-3xl font-bold tracking-tight tabular-nums">
                {qtd === undefined ? <span aria-label="Aguardando consulta">—</span> : numero.format(qtd)+(titulo==="Taxa de aceitação"?"%":"")}
              </p>
              {detalhe && <p className="mt-1 text-sm text-muted-foreground">{detalhe}</p>}
            </CardContent>
          </Card>
        ))}
      </div>

      <AtendimentoHoje />

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Card className="rounded-xl">
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3 space-y-0 px-4 py-4 sm:px-5">
            <CardTitle className="text-lg">Atividade recente</CardTitle>
            <select className="h-9 rounded-md border border-input bg-background px-2 text-sm"
              aria-label="Filtrar atividade" value={filtro} disabled={!painel}
              onChange={(event) => {
                setFiltro(event.target.value);
                setPagina(1);
              }}>
              <option value="tudo">Todos os eventos</option>
              <option value="envio">Envios</option>
              <option value="resposta">Respostas</option>
            </select>
          </CardHeader>
          {painel && eventos.length > 0 ? (
            <ul className="divide-y border-t">
              {eventosDaPagina.map(evento => <LinhaAtividade key={`${evento.tipo}/${evento.id}`} evento={evento} hoje={painel.hoje} />)}
            </ul>
          ) : (
            <p className="border-t px-4 py-4 text-sm text-muted-foreground sm:px-5">
              {painel ? "Nenhum evento encontrado." : "Consulte o Dashboard para ver os últimos eventos."}
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t px-4 py-3 sm:px-5">
            {pode("historico") && <Link to="/history" className="text-sm font-semibold text-accent-foreground hover:underline">Abrir histórico completo</Link>}
            {totalPaginas > 1 && (
              <nav aria-label="Páginas da atividade recente" className="flex items-center gap-2">
                <Button type="button" size="sm" variant="outline" className="h-7 px-2 text-xs"
                  disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>
                  Anterior
                </Button>
                <span className="text-xs tabular-nums" aria-live="polite">Página {pagina}</span>
                <Button type="button" size="sm" variant="outline" className="h-7 px-2 text-xs"
                  disabled={pagina >= totalPaginas} onClick={() => setPagina(pagina + 1)}>
                  Próxima
                </Button>
              </nav>
            )}
          </div>
        </Card>

        <Card className="rounded-xl">
          <CardHeader className="px-4 py-4 sm:px-5"><CardTitle className="text-lg">Próximos envios</CardTitle></CardHeader>
          {painel && painel.proximos.length > 0 ? (
            <ul className="divide-y border-t">
              {painel.proximos.map(item => {
                const instante = new Date(item.agendado_em);
                return (
                  <li key={item.id} className="flex items-start gap-3 px-4 py-3 sm:px-5">
                    <time dateTime={item.agendado_em} className={`shrink-0 rounded-lg px-2.5 py-2 text-center text-xs font-bold uppercase ${destaqueLaranja}`}>
                      {diaCurto.format(instante)}
                    </time>
                    <div className="min-w-0">
                      <p className="break-words text-sm font-semibold">{item.empresa || item.nome_modelo}</p>
                      <p className="text-sm text-muted-foreground">
                        {hora.format(instante)} · {numero.format(item.quantidade)} {item.quantidade === 1 ? "mensagem" : "mensagens"}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="border-t px-4 py-4 text-sm text-muted-foreground sm:px-5">
              {painel ? "Nenhum envio agendado." : "Os agendamentos aparecem após a consulta."}
            </p>
          )}
          <p className="border-t px-4 py-3 text-sm text-muted-foreground sm:px-5">Horário de Brasília</p>
        </Card>
      </div>

      {painel && (
        <Card className="rounded-xl">
          <details className="p-4 sm:px-5">
            <summary className="cursor-pointer font-semibold">Indicadores por período de envio</summary>
            <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={consultarPeriodo}>
              <div className="space-y-1">
                <Label htmlFor="dash-inicio">Data inicial do envio</Label>
                <Input id="dash-inicio" name="inicio" type="date" />
              </div>
              <div className="space-y-1">
                <Label htmlFor="dash-fim">Data final do envio</Label>
                <Input id="dash-fim" name="fim" type="date" />
              </div>
              <Button type="submit" disabled={carregando}>Aplicar período</Button>
              <Button type="reset" variant="outline" disabled={carregando} onClick={() => void consultar("periodo")}>Limpar período</Button>
            </form>
            {resumo && (
              <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {indicadoresPeriodo.map(([id, titulo]) => (
                  <div key={id} className="rounded-lg border bg-muted/20 p-3">
                    <dt className="text-sm text-muted-foreground">{titulo}</dt>
                    <dd className="text-xl font-bold tabular-nums">{numero.format(resumo[id])}</dd>
                  </div>
                ))}
              </dl>
            )}
          </details>
        </Card>
      )}
    </section>
  );
};

export default Dashboard;
