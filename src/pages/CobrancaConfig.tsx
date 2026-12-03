import { Fragment, useEffect, useState, type FormEvent } from "react";
import { ChevronDown, ClipboardList, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useSidebar } from "@/components/ui/sidebar";
import { cn } from "@/lib/utils";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

type Parcela = { titulo: string; parcela: string; vencimento: string; saldo: string };
type Cliente = { id: string; nome: string; saldo: string; parcelas: Parcela[]; versao: string };
type Modelo = { id: string; nome: string; boleto_dias?: number | null };
type Empreendimento = { id: number; nome: string; empresa: number; centro_custo: number; remetente: string };
type Opcoes = {
  habilitado: boolean;
  hoje?: string;
  resposta_automatica?: boolean;
  agendamento?: boolean;
  remetentes: { id: string; nome: string; modelos: Modelo[] }[];
};
type Resultado = { id: string; status: string; detalhe: string | null; boleto?: { titulo: string; parcela: string } };
type Agendamento = {
  id: string; agendado_em: string; status: string; quantidade: number; nome_modelo: string;
  resumo: Record<string, number> | null;
};
const statusAgendamento: Record<string, string> = {
  pendente: "Aguardando horário", processando: "Processando", concluido: "Concluído",
  cancelado: "Cancelado", expirado: "Expirado", conferir: "Conferir histórico",
};
const dataEnvio = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short", timeStyle: "short", timeZone: "America/Sao_Paulo",
});
type FiltrosConsulta =
  { origem: "inadimplencia"; empresa?: number; centro_custo?: number } |
  { origem: "cobranca"; centro_custo: number; inicio: string; fim: string; apenas_vencidas: boolean };
type Consulta = { chave: string } & FiltrosConsulta;
const statusEnvio: Record<string, string> = {
  aceito: "Aceito pela Zenvia", recusado: "Recusado", ignorado: "Não enviado",
  incerto: "Aguardando conferência", processando: "Registrado para conferência",
};

const apiUrl = import.meta.env.VITE_API_URL || "http://localhost:8000";
const moeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const formatarData = (data: string) => data.split("-").reverse().join("/");
const normalizar = (texto: string) => texto.toLocaleLowerCase("pt-BR").normalize("NFD").replace(/\p{Diacritic}/gu, "");
const chaveParcela = (item: Pick<Parcela, "titulo" | "parcela">) => `${item.titulo}/${item.parcela}`;
const chaveResultado = (resultado: Resultado) => resultado.boleto ? `${resultado.id}/${chaveParcela(resultado.boleto)}` : resultado.id;
const avisoPadrao = "Agradecemos a sua mensagem. Este número é usado para avisos de cobrança. Para dúvidas ou segunda via de boleto, entre em contato com o Financeiro.";

export default function CobrancaConfig({ inadimplencia = false }: { inadimplencia?: boolean }) {
  const { state: estadoMenu } = useSidebar();
  const [empreendimentos, setEmpreendimentos] = useState<Empreendimento[]>([]);
  const [empreendimentoId, setEmpreendimentoId] = useState("");
  const [empresaSienge, setEmpresaSienge] = useState("");
  const [centroSienge, setCentroSienge] = useState("");
  const [clientes, setClientes] = useState<Cliente[] | null>(null);
  const [selecionados, setSelecionados] = useState(new Set<string>());
  const [busca, setBusca] = useState("");
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState("");
  const [revisar, setRevisar] = useState(false);
  const [consulta, setConsulta] = useState<Consulta | null>(null);
  const [chaveConsulta, setChaveConsulta] = useState("");
  const [filtrosPendentes, setFiltrosPendentes] = useState<FiltrosConsulta | null>(null);
  const [opcoes, setOpcoes] = useState<Opcoes | null>(null);
  const [remetente, setRemetente] = useState("");
  const [modelo, setModelo] = useState("");
  const [chaveEnvio, setChaveEnvio] = useState("");
  const [lote, setLote] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [resultados, setResultados] = useState<Resultado[]>([]);
  const [erroEnvio, setErroEnvio] = useState("");
  const [parcelasEscolhidas, setParcelasEscolhidas] = useState<Record<string, string[]>>({});
  const [expandidos, setExpandidos] = useState(new Set<string>());
  const [boletosValidados, setBoletosValidados] = useState<Resultado[]>([]);
  const [validandoBoletos, setValidandoBoletos] = useState(false);
  const [envioIniciado, setEnvioIniciado] = useState(false);
  const [responderAutomaticamente, setResponderAutomaticamente] = useState(false);
  const [textoResposta, setTextoResposta] = useState(avisoPadrao);
  const [agendar, setAgendar] = useState(false);
  const [horario, setHorario] = useState("");
  const [avisoAgendamento, setAvisoAgendamento] = useState("");
  const [agendamentos, setAgendamentos] = useState<Agendamento[] | null>(null);
  const [gerenciando, setGerenciando] = useState(false);
  const [chaveCancelar, setChaveCancelar] = useState("");
  const [erroAgendamentos, setErroAgendamentos] = useState("");
  const modelosDoRemetente = opcoes?.remetentes.find(item => item.id === remetente)?.modelos ?? [];
  const modelos = modelosDoRemetente.filter(item => !inadimplencia || item.boleto_dias == null);
  const diasBoleto = modelos.find(item => item.id === modelo)?.boleto_dias;
  const comBoleto = diasBoleto != null;
  const diaEnvio = revisar && agendar ? horario.slice(0, 10) : opcoes?.hoje;
  const vencimentoBoleto = diasBoleto != null && diaEnvio
    ? new Date(Date.parse(diaEnvio) + diasBoleto * 86_400_000).toISOString().slice(0, 10)
    : "";

  const visiveis = (clientes ?? []).filter((cliente) => {
    const termo = normalizar(busca.trim());
    return normalizar(cliente.nome).includes(termo) || cliente.id.includes(termo) ||
      cliente.parcelas.some(({ titulo }) => titulo.includes(termo));
  });
  const selecao = (clientes ?? []).filter(({ id }) => selecionados.has(id));
  const totalSelecionado = selecao.reduce((total, cliente) => total + Number(cliente.saldo), 0);
  const todosVisiveis = visiveis.length > 0 && visiveis.every(({ id }) => selecionados.has(id));
  const boletosSelecionados = comBoleto ? selecao.flatMap(parcelasEscolhidasDoCliente) : [];
  const totalEnvios = comBoleto ? boletosSelecionados.length : selecao.length;
  const valorBoletos = boletosSelecionados.reduce((total, parcela) => total + Number(parcela.saldo), 0);
  const mostrarResumo = !inadimplencia && selecao.length > 0;
  const todosComParcela = selecao.every(cliente => parcelasEscolhidasDoCliente(cliente).length > 0);
  const boletosProntos = todosComParcela && boletosValidados.length === totalEnvios &&
    boletosValidados.every(item => item.status === "disponivel");

  useEffect(() => {
    const controle = new AbortController();
    fetch(`${apiUrl}/zenvia/cobranca-manual/empreendimentos`, { signal: controle.signal }).then(async (resposta) => {
      if (resposta.ok) setEmpreendimentos(await resposta.json());
    }).catch(() => {
      // Os campos de empresa e centro de custo permitem a consulta manual.
    });
    return () => controle.abort();
  }, []);

  function preencherEmpreendimento(id: string) {
    const escolhido = empreendimentos.find(item => String(item.id) === id);
    setEmpreendimentoId(id);
    setEmpresaSienge(escolhido ? String(escolhido.empresa) : "");
    setCentroSienge(escolhido ? String(escolhido.centro_custo) : "");
    setClientes(null);
    setConsulta(null);
    setErro("");
  }

  function editarCodigo(campo: "empresa" | "centro", valor: string) {
    if (campo === "empresa") setEmpresaSienge(valor);
    else setCentroSienge(valor);
    if (empreendimentoId) {
      setEmpreendimentoId("");
      setClientes(null);
      setConsulta(null);
      setErro("");
    }
  }

  function estaMarcada(cliente: Cliente, parcela: Parcela) {
    return parcelasEscolhidasDoCliente(cliente).some(item => chaveParcela(item) === chaveParcela(parcela));
  }

  function parcelasElegiveis(cliente: Cliente) {
    return cliente.parcelas.filter(item => item.vencimento === vencimentoBoleto);
  }

  function parcelasEscolhidasDoCliente(cliente: Cliente) {
    const elegiveis = parcelasElegiveis(cliente);
    if (elegiveis.length === 1) return elegiveis;
    return elegiveis.filter(item => parcelasEscolhidas[cliente.id]?.includes(chaveParcela(item)));
  }

  function marcarParcela(cliente: Cliente, parcela: Parcela, marcado: boolean) {
    const chave = chaveParcela(parcela);
    setParcelasEscolhidas(anteriores => {
      const lista = new Set(anteriores[cliente.id] ?? []);
      if (marcado) lista.add(chave);
      else lista.delete(chave);
      return { ...anteriores, [cliente.id]: [...lista] };
    });
    setBoletosValidados([]);
    setErroEnvio("");
  }

  function dadosDestinatario(cliente: Cliente, concluidos: Set<string> = new Set()) {
    const boletos = comBoleto ? parcelasEscolhidasDoCliente(cliente)
      .filter(item => !concluidos.has(`${cliente.id}/${chaveParcela(item)}`))
      .map(({ titulo, parcela }) => ({ titulo, parcela })) : undefined;
    return { id: cliente.id, versao: cliente.versao, boletos };
  }

  function selecionar(ids: string[], marcado: boolean) {
    setSelecionados((anteriores) => {
      const atualizados = new Set(anteriores);
      ids.forEach((id) => {
        if (marcado) atualizados.add(id);
        else atualizados.delete(id);
      });
      return atualizados;
    });
  }

  async function consultar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const campos = new FormData(event.currentTarget);
    const empresa = String(campos.get("empresa") ?? "");
    const centro = String(campos.get("centro_custo") ?? "");
    const filtros: FiltrosConsulta = inadimplencia ? {
      origem: "inadimplencia",
      empresa: empresa ? Number(empresa) : undefined,
      centro_custo: centro ? Number(centro) : undefined,
    } : {
      origem: "cobranca",
      centro_custo: Number(campos.get("centro_custo")),
      inicio: String(campos.get("inicio")),
      fim: String(campos.get("fim")),
      apenas_vencidas: campos.has("apenas_vencidas"),
    };
    if (!chaveConsulta) {
      setFiltrosPendentes(filtros);
      return;
    }
    await executarConsulta({ ...filtros, chave: chaveConsulta });
  }

  async function liberarConsulta(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!filtrosPendentes) return;
    const chave = String(new FormData(event.currentTarget).get("chave"));
    setFiltrosPendentes(null);
    await executarConsulta({ ...filtrosPendentes, chave });
  }

  async function executarConsulta(selecionada: Consulta) {
    const filtrosInadimplencia = new URLSearchParams();
    if (selecionada.origem === "inadimplencia") {
      if (selecionada.empresa) filtrosInadimplencia.set("empresa", String(selecionada.empresa));
      if (selecionada.centro_custo) filtrosInadimplencia.set("centro_custo", String(selecionada.centro_custo));
    }
    const caminho = selecionada.origem === "inadimplencia" ? `inadimplencia?${filtrosInadimplencia}` : `clientes?${new URLSearchParams({
      centro_custo: String(selecionada.centro_custo),
      inicio: selecionada.inicio,
      fim: selecionada.fim,
      apenas_vencidas: String(selecionada.apenas_vencidas),
    })}`;
    const headers = { "X-Zenvia-Preview-Key": selecionada.chave };
    setCarregando(true);
    setErro("");
    setClientes(null);
    setConsulta(null);
    setOpcoes(null);
    setRemetente("");
    setModelo("");
    setBusca("");
    setSelecionados(new Set());
    try {
      const resposta = await fetch(`${apiUrl}/zenvia/cobranca-manual/${caminho}`, {
        headers,
        cache: "no-store",
      });
      if (resposta.status === 401) setChaveConsulta("");
      else if (resposta.ok || resposta.status === 502) setChaveConsulta(selecionada.chave);
      if (!resposta.ok) {
        const dados = await resposta.json();
        setErro(typeof dados.detail === "string" ? dados.detail : "Confira os filtros da consulta.");
        return;
      }
      setClientes(await resposta.json());
      setParcelasEscolhidas({});
      setExpandidos(new Set());
      setConsulta(selecionada);
      const catalogo = await fetch(`${apiUrl}/zenvia/cobranca-manual/opcoes`, { headers, cache: "no-store" });
      if (catalogo.ok) {
        const dados: Opcoes = await catalogo.json();
        setOpcoes(dados);
        const escolhido = empreendimentos.find(item => String(item.id) === empreendimentoId
          && item.centro_custo === selecionada.centro_custo
          && (selecionada.origem === "cobranca" || item.empresa === selecionada.empresa));
        if (escolhido && dados.remetentes.some(item => item.id === escolhido.remetente)) {
          setRemetente(escolhido.remetente);
        }
      }
    } catch {
      setErro("Não foi possível concluir a consulta.");
    } finally {
      setCarregando(false);
    }
  }

  function abrirRevisao() {
    setLote(crypto.randomUUID());
    setResultados([]);
    setErroEnvio("");
    setChaveEnvio("");
    setBoletosValidados([]);
    setEnvioIniciado(false);
    setResponderAutomaticamente(false);
    setTextoResposta(avisoPadrao);
    setAgendar(false);
    setHorario("");
    setAvisoAgendamento("");
    setRevisar(true);
  }

  async function validarBoletos() {
    if (!consulta || !comBoleto || validandoBoletos || !todosComParcela) return;
    const { chave, ...filtros } = consulta;
    setValidandoBoletos(true);
    setBoletosValidados([]);
    setErroEnvio("");
    try {
      const resultados: Resultado[] = [];
      for (let i = 0; i < selecao.length; i += 5) {
        const resposta = await fetch(`${apiUrl}/zenvia/cobranca-manual/boletos/validar`, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Zenvia-Preview-Key": chave },
          body: JSON.stringify({ ...filtros, id: lote, remetente, modelo, clientes: selecao.slice(i, i + 5).map(cliente => dadosDestinatario(cliente)) }),
        });
        const dados = await resposta.json();
        if (!resposta.ok) {
          setErroEnvio(typeof dados.detail === "string" ? dados.detail : "Não foi possível conferir os boletos.");
          return;
        }
        resultados.push(...dados.resultados);
        if (dados.resultados.some((item: Resultado) => item.status !== "disponivel")) break;
      }
      setBoletosValidados(resultados);
    } catch {
      setErroEnvio("Não foi possível conferir os boletos no Sienge.");
    } finally {
      setValidandoBoletos(false);
    }
  }

  async function enviarSelecionados(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!consulta || !modelo || !remetente || enviando || !opcoes?.habilitado || !chaveEnvio) return;
    if (comBoleto && (agendar ? !todosComParcela : !boletosProntos)) return;
    if (agendar && (!horario || inadimplencia || avisoAgendamento)) return;
    if (responderAutomaticamente && (!opcoes.resposta_automatica || !textoResposta.trim())) return;
    const { chave, ...filtros } = consulta;
    const concluidos = new Set(resultados.map(chaveResultado));
    const pendentes = selecao.map(cliente => dadosDestinatario(cliente, concluidos))
      .filter(item => comBoleto ? item.boletos?.length : !concluidos.has(item.id));
    const headers = {
      "Content-Type": "application/json",
      "X-Zenvia-Preview-Key": chave,
      "X-Zenvia-Send-Key": chaveEnvio,
    };
    setEnviando(true);
    setEnvioIniciado(true);
    setErroEnvio("");
    try {
      if (agendar) {
        const resposta = await fetch(`${apiUrl}/zenvia/cobranca-manual/agendamentos`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            ...filtros, id: lote, remetente, modelo, clientes: selecao.map(cliente => dadosDestinatario(cliente)),
            agendado_em: `${horario}:00-03:00`,
            resposta_automatica: responderAutomaticamente ? textoResposta.trim() : undefined,
          }),
        });
        const dados = await resposta.json();
        if (!resposta.ok) {
          setErroEnvio(typeof dados.detail === "string" ? dados.detail : "Não foi possível agendar o envio.");
          return;
        }
        setAvisoAgendamento(`Agendamento registrado para ${dataEnvio.format(new Date(dados.agendado_em))}.`);
        setChaveEnvio("");
        setAgendamentos(null);
        return;
      }
      for (let i = 0; i < pendentes.length; i += 5) {
        const clientes = pendentes.slice(i, i + 5);
        const resposta = await fetch(`${apiUrl}/zenvia/cobranca-manual/enviar`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            ...filtros,
            id: lote,
            remetente,
            modelo,
            clientes,
            resposta_automatica: responderAutomaticamente ? textoResposta.trim() : undefined,
          }),
        });
        const dados = await resposta.json();
        if (!resposta.ok) {
          setErroEnvio(typeof dados.detail === "string" ? dados.detail : "Não foi possível concluir o lote.");
          return;
        }
        setResultados(anteriores => [...anteriores, ...dados.resultados]);
      }
      setChaveEnvio("");
    } catch {
      setErroEnvio(agendar ? "Não foi possível confirmar. Tente de novo neste mesmo lote ou confira Agendamentos."
        : "O envio foi interrompido. Retome o mesmo lote para conferir os envios já registrados.");
    } finally {
      setEnviando(false);
    }
  }

  async function carregarAgendamentos(cancelarId?: string) {
    if (!chaveConsulta || gerenciando) return;
    setGerenciando(true);
    setErroAgendamentos("");
    const headers = { "X-Zenvia-Preview-Key": chaveConsulta, "X-Zenvia-Send-Key": chaveCancelar };
    const url = `${apiUrl}/zenvia/cobranca-manual/agendamentos`;
    try {
      if (cancelarId) {
        const cancelamento = await fetch(`${url}/${cancelarId}`, { method: "DELETE", headers });
        if (!cancelamento.ok) {
          const dados = await cancelamento.json();
          setErroAgendamentos(dados.detail ?? "Não foi possível confirmar o cancelamento.");
        } else {
          setChaveCancelar("");
        }
      }
      const resposta = await fetch(url, { headers, cache: "no-store" });
      if (!resposta.ok) throw new Error("O histórico de agendamentos está indisponível.");
      setAgendamentos(await resposta.json());
    } catch {
      setErroAgendamentos("Não foi possível consultar os agendamentos.");
    } finally {
      setGerenciando(false);
    }
  }

  const Revisao = inadimplencia ? Dialog : Sheet;
  const PainelRevisao = inadimplencia ? DialogContent : SheetContent;
  const CabecalhoRevisao = inadimplencia ? DialogHeader : SheetHeader;
  const TituloRevisao = inadimplencia ? DialogTitle : SheetTitle;
  const DescricaoRevisao = inadimplencia ? DialogDescription : SheetDescription;

  const podeConfirmar = opcoes?.habilitado && remetente && modelo && !avisoAgendamento &&
    resultados.length < totalEnvios && (agendar
      ? horario && (!comBoleto || todosComParcela)
      : !comBoleto || boletosProntos);

  const confirmarEnvio = (
    <Button type="submit" form="confirmar-cobranca" disabled={enviando || (responderAutomaticamente && !textoResposta.trim())}>
      {agendar ? (enviando ? "Agendando…" : "Confirmar agendamento")
        : enviando ? "Enviando…" : erroEnvio ? "Retomar o mesmo lote" : "Confirmar envio pela Zenvia"}
    </Button>
  );

  const configuracaoEnvio = (
    <>
      <div className={cn("grid gap-4 sm:grid-cols-2", !inadimplencia && "rounded-lg border bg-muted/30 p-3")}>
        <div className="space-y-1">
          <Label htmlFor="remetente-zenvia">Número remetente</Label>
          <select id="remetente-zenvia" className="w-full rounded-md border bg-background p-2 text-sm"
            disabled={!opcoes?.remetentes.length} value={remetente} onChange={(event) => {
              setRemetente(event.target.value);
              setModelo("");
            }}>
            <option value="">Escolher número</option>
            {opcoes?.remetentes.map(item => <option key={item.id} value={item.id}>{item.nome}</option>)}
          </select>
        </div>
        <div className="space-y-1">
          <Label htmlFor="modelo-zenvia">Modelo de mensagem</Label>
          <select id="modelo-zenvia" className="w-full rounded-md border bg-background p-2 text-sm"
            disabled={!modelos.length} value={modelo} onChange={(event) => setModelo(event.target.value)}>
            <option value="">Escolher modelo</option>
            {modelos.map(item => <option key={item.id} value={item.id}>{item.nome}</option>)}
          </select>
        </div>
      </div>
      {!opcoes?.habilitado && <p className="text-sm text-muted-foreground">
        O envio está disponível após configurar o remetente, os modelos aprovados e as credenciais da Zenvia no backend.
      </p>}
    </>
  );

  return (
    <section className={cn("mx-auto max-w-7xl space-y-6 p-4 md:p-6", mostrarResumo && "pb-36 md:pb-28")}>
      <header>
        <h1 className="text-3xl font-bold tracking-tight">{inadimplencia ? "Cobrança de inadimplência" : "Cobrança manual"}</h1>
        <p className="mt-1 text-muted-foreground">
          {inadimplencia ? "Consulte os títulos classificados como inadimplentes no Sienge e selecione os clientes para cobrar pela Zenvia."
            : "Consulte as parcelas em aberto no Sienge e escolha os clientes da cobrança."}
        </p>
      </header>

      {!inadimplencia && opcoes?.agendamento && chaveConsulta && (
        <Card>
          <CardHeader><CardTitle>Agendamentos da cobrança</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <Button type="button" variant="outline" disabled={gerenciando} onClick={() => carregarAgendamentos()}>
              {agendamentos ? "Atualizar agendamentos" : "Ver agendamentos"}
            </Button>
            {erroAgendamentos && <p role="alert" className="text-sm text-destructive">{erroAgendamentos}</p>}
            {agendamentos?.length === 0 && <p className="text-sm text-muted-foreground">Nenhum agendamento.</p>}
            {agendamentos?.some(item => item.status === "pendente") && (
              <div className="max-w-sm space-y-1">
                <Label htmlFor="chave-cancelar">Chave de envio para cancelar</Label>
                <Input id="chave-cancelar" type="password" autoComplete="off" value={chaveCancelar}
                  onChange={event => setChaveCancelar(event.target.value)} disabled={gerenciando} />
              </div>
            )}
            {agendamentos && <ul className="divide-y">
              {agendamentos.map(item => (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                  <div>
                    <p>{dataEnvio.format(new Date(item.agendado_em))} · {item.nome_modelo}</p>
                    <p className="text-muted-foreground">{item.quantidade} mensagem(ns) · {statusAgendamento[item.status] ?? item.status}
                      {item.resumo && ` · ${item.resumo.aceito} aceito(s) pela Zenvia`}
                    </p>
                  </div>
                  {item.status === "pendente" && (
                    <Button type="button" variant="outline" disabled={!chaveCancelar || gerenciando}
                      onClick={() => carregarAgendamentos(item.id)}>Cancelar agendamento</Button>
                  )}
                </li>
              ))}
            </ul>}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className={cn(!inadimplencia && "px-4 py-4 sm:px-6")}><CardTitle>{inadimplencia ? "Consultar títulos inadimplentes" : "Consultar clientes"}</CardTitle></CardHeader>
        <CardContent className={cn(!inadimplencia && "px-4 pb-4 sm:px-6")}>
          <form onSubmit={consultar} className="space-y-4">
            <div className={cn("grid gap-4 sm:grid-cols-2", inadimplencia ? "lg:grid-cols-3" :
              "xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)]")}>
              <div className="space-y-1">
                <Label htmlFor="empreendimento-cobranca">Empreendimento</Label>
                <select id="empreendimento-cobranca" className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={empreendimentoId} disabled={carregando || !empreendimentos.length}
                  onChange={(event) => preencherEmpreendimento(event.target.value)}>
                  <option value="">Informar códigos manualmente</option>
                  {empreendimentos.map(item => <option key={item.id} value={item.id}>{item.nome}</option>)}
                </select>
              </div>
              {inadimplencia ? (
                <>
                  <div className="space-y-1">
                    <Label htmlFor="empresa">Empresa</Label>
                    <Input id="empresa" name="empresa" type="number" min="1" placeholder="Todas" value={empresaSienge}
                      disabled={carregando} onChange={(event) => editarCodigo("empresa", event.target.value)} />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="centro-inadimplencia">Centro de custo</Label>
                    <Input id="centro-inadimplencia" name="centro_custo" type="number" min="1" placeholder="Todos" value={centroSienge}
                      disabled={carregando} onChange={(event) => editarCodigo("centro", event.target.value)} />
                  </div>
                </>
              ) : (
                <>
                  <div className="space-y-1">
                    <Label htmlFor="centro">ID do centro de custo</Label>
                    <Input id="centro" name="centro_custo" type="number" min="1" required value={centroSienge}
                      disabled={carregando} onChange={(event) => editarCodigo("centro", event.target.value)} />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="inicio">Vencimento de</Label>
                    <Input id="inicio" name="inicio" type="date" required />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="fim">Vencimento até</Label>
                    <Input id="fim" name="fim" type="date" required />
                  </div>
                </>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-4">
              {!inadimplencia && (
                <Label className="flex items-center gap-2">
                  <input name="apenas_vencidas" type="checkbox" className="accent-primary" />
                  Apenas parcelas vencidas
                </Label>
              )}
              <Button type="submit" disabled={carregando}>
                <Search className="mr-2 h-4 w-4" />{carregando ? "Consultando…" : "Buscar no Sienge"}
              </Button>
            </div>
          </form>
          {erro && <p className="mt-4 text-sm text-destructive" role="alert">{erro}</p>}
        </CardContent>
      </Card>

      {clientes && (
        <Card>
          <CardHeader className={cn(!inadimplencia && "px-4 py-4 sm:px-6")}>
            <CardTitle>{inadimplencia ? "Clientes com títulos inadimplentes" : "Clientes com parcelas em aberto"}</CardTitle>
          </CardHeader>
          <CardContent className={cn(inadimplencia ? "space-y-4" : "grid gap-4 px-4 pb-4 sm:px-6")}>
            {!inadimplencia && configuracaoEnvio}
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-52 flex-1 space-y-1">
                <Label htmlFor="buscar-cliente">Buscar por cliente, código ou título</Label>
                <Input id="buscar-cliente" type="search" value={busca} onChange={(event) => setBusca(event.target.value)} />
              </div>
              <Button variant="outline" disabled={!visiveis.length}
                onClick={() => selecionar(visiveis.map(({ id }) => id), !todosVisiveis)}>
                {todosVisiveis ? "Desmarcar resultados" : "Selecionar todos os resultados"}
              </Button>
            </div>
            <p className="text-sm text-muted-foreground" role="status">
              {visiveis.length} de {clientes.length} clientes
              {inadimplencia && ` · ${selecao.length} selecionados · ${moeda.format(totalSelecionado)}`}
            </p>
            {visiveis.length > 0 ? (
              <div className={cn(!inadimplencia && "rounded-lg border")}>
              <Table>
                <TableHeader>
                  <TableRow className={cn(!inadimplencia && "bg-muted/45")}>
                    <TableHead className={cn(!inadimplencia && "w-10")}><span className={cn(!inadimplencia && "sr-only")}>Selecionar</span></TableHead>
                    <TableHead>Cliente</TableHead>
                    {inadimplencia && <TableHead>Títulos</TableHead>}
                    <TableHead>Parcelas</TableHead>
                    <TableHead className={cn(!inadimplencia && "text-right")}>Saldo em aberto</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {visiveis.map((cliente) => (
                    <Fragment key={cliente.id}>
                    <TableRow data-state={selecionados.has(cliente.id) ? "selected" : undefined}
                      className={cn(!inadimplencia && "data-[state=selected]:bg-primary/10")}>
                      <TableCell>
                        <Checkbox aria-label={`Selecionar ${cliente.nome}, código ${cliente.id}`}
                          checked={selecionados.has(cliente.id)}
                          onCheckedChange={(marcado) => selecionar([cliente.id], marcado === true)} />
                      </TableCell>
                      <TableCell className="font-medium">
                        {cliente.nome} <span className={cn("text-muted-foreground", !inadimplencia && "block text-xs")}>#{cliente.id}</span>
                      </TableCell>
                      {inadimplencia && <TableCell>{[...new Set(cliente.parcelas.map(item => item.titulo))].join(", ")}</TableCell>}
                      <TableCell>
                        {!inadimplencia ? <Button type="button" size="sm" variant="ghost"
                          aria-expanded={expandidos.has(cliente.id)}
                          onClick={() => setExpandidos(anteriores => {
                            const ids = new Set(anteriores);
                            if (ids.has(cliente.id)) ids.delete(cliente.id);
                            else ids.add(cliente.id);
                            return ids;
                          })}>
                          <span className="tabular-nums">{cliente.parcelas.length}</span>
                          <ChevronDown aria-hidden="true" className={cn("ml-1 h-4 w-4", expandidos.has(cliente.id) && "rotate-180")} />
                          <span className="sr-only">{expandidos.has(cliente.id) ? "Ocultar parcelas de" : "Ver parcelas de"} {cliente.nome}</span>
                        </Button> : cliente.parcelas.length}
                      </TableCell>
                      <TableCell className={cn(!inadimplencia && "whitespace-nowrap text-right font-medium tabular-nums")}>{moeda.format(Number(cliente.saldo))}</TableCell>
                    </TableRow>
                    {!inadimplencia && expandidos.has(cliente.id) && (
                      <TableRow><TableCell colSpan={4} className="bg-muted/30">
                        <ul className="divide-y px-2 sm:px-4">
                          {cliente.parcelas.map(item => (
                            <li key={chaveParcela(item)} className="grid grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-1 py-2 sm:grid-cols-[auto_1fr_auto_auto] sm:gap-x-6">
                              {comBoleto && item.vencimento === vencimentoBoleto && (
                                <input type="checkbox" className="col-start-1 row-start-1 size-4 accent-primary"
                                  aria-label={`Selecionar boleto do título ${item.titulo}, parcela ${item.parcela}`}
                                  checked={selecionados.has(cliente.id) && estaMarcada(cliente, item)}
                                  disabled={selecionados.has(cliente.id) && parcelasElegiveis(cliente).length === 1}
                                  onChange={event => {
                                    if (event.target.checked) selecionar([cliente.id], true);
                                    marcarParcela(cliente, item, event.target.checked);
                                  }} />
                              )}
                              <span className="col-start-2 row-start-1">Título {item.titulo} · Parcela {item.parcela}</span>
                              <span className="col-start-2 row-start-2 text-xs text-muted-foreground sm:col-start-3 sm:row-start-1">
                                <span className="sr-only">Vencimento </span>{formatarData(item.vencimento)}
                              </span>
                              <strong className="col-start-3 row-start-1 whitespace-nowrap tabular-nums sm:col-start-4">{moeda.format(Number(item.saldo))}</strong>
                            </li>
                          ))}
                        </ul>
                      </TableCell></TableRow>
                    )}
                    </Fragment>
                  ))}
                </TableBody>
              </Table>
              </div>
            ) : <p className="py-4 text-sm text-muted-foreground">Nenhum cliente encontrado com esses filtros.</p>}
            {inadimplencia && configuracaoEnvio}
            {inadimplencia && <Button disabled={!selecao.length} onClick={abrirRevisao}>
              <ClipboardList className="mr-2 h-4 w-4" /> Revisar clientes selecionados
            </Button>}
          </CardContent>
        </Card>
      )}

      {mostrarResumo && (
        <div className={cn(
          "fixed inset-x-0 bottom-0 z-30 border-t bg-card shadow-lg",
          estadoMenu === "collapsed" ? "md:left-[var(--sidebar-width-icon)]" : "md:left-[var(--sidebar-width)]",
        )}>
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:px-6">
            <dl className="flex items-center gap-4 text-xs sm:gap-8" aria-live="polite">
              <div>
                <dt className="text-muted-foreground">Clientes</dt>
                <dd className="text-sm font-semibold tabular-nums">{selecao.length}</dd>
              </div>
              {comBoleto && (
                <div>
                  <dt className="text-muted-foreground">Boletos</dt>
                  <dd className="text-sm font-semibold tabular-nums">{boletosSelecionados.length}</dd>
                </div>
              )}
              <div>
                <dt className="text-muted-foreground">{comBoleto ? "Valor dos boletos" : "Saldo em aberto"}</dt>
                <dd className="text-sm font-semibold tabular-nums">{moeda.format(comBoleto ? valorBoletos : totalSelecionado)}</dd>
              </div>
            </dl>
            <div className="flex w-full justify-end gap-2 sm:w-auto">
              <Button type="button" variant="ghost" onClick={() => {
                setSelecionados(new Set());
                setParcelasEscolhidas({});
              }}>Limpar</Button>
              <Button type="button" onClick={abrirRevisao}>
                <ClipboardList className="mr-2 h-4 w-4" /> Revisar seleção
              </Button>
            </div>
          </div>
        </div>
      )}

      <Dialog open={filtrosPendentes !== null} onOpenChange={(aberto) => { if (!aberto) setFiltrosPendentes(null); }}>
        <DialogContent className="sm:max-w-sm">
          <DialogHeader>
            <DialogTitle>Liberar consulta</DialogTitle>
            <DialogDescription>Informe a chave uma vez enquanto esta página estiver aberta.</DialogDescription>
          </DialogHeader>
          <form onSubmit={liberarConsulta} className="space-y-3">
            <Label htmlFor="chave-liberar-consulta">Chave de acesso</Label>
            <Input id="chave-liberar-consulta" name="chave" type="password" autoComplete="off" required />
            <Button type="submit">Consultar</Button>
          </form>
        </DialogContent>
      </Dialog>

      <Revisao open={revisar} onOpenChange={(aberto) => { if (!enviando && !validandoBoletos) setRevisar(aberto); }}>
        <PainelRevisao className={inadimplencia ? "max-h-[85vh] overflow-auto sm:max-w-xl" :
          "flex h-[100dvh] w-full flex-col gap-0 p-0 sm:max-w-xl"}>
          <CabecalhoRevisao className={cn(!inadimplencia && "shrink-0 border-b p-4 pr-10 text-left sm:p-6 sm:pr-12")}>
            <TituloRevisao>Revisão da cobrança</TituloRevisao>
            <DescricaoRevisao>
              {selecao.length} clientes · {moeda.format(totalSelecionado)} em aberto.
              {remetente && modelo && ` Remetente: ${opcoes?.remetentes.find(item => item.id === remetente)?.nome}. Modelo: ${modelos.find(item => item.id === modelo)?.nome}.`}
            </DescricaoRevisao>
          </CabecalhoRevisao>
          <div className={inadimplencia ? "contents" : "min-h-0 flex-1 space-y-4 overflow-y-auto p-4 sm:p-6"}>
          {!inadimplencia && (
            <p className="rounded-lg bg-primary/10 p-3 text-sm font-semibold" role="status">
              {selecao.length} cliente(s)
              {modelo && ` · ${totalEnvios} mensagem(ns)`}
              {comBoleto && ` · ${boletosSelecionados.length} PDF(s) · ${moeda.format(valorBoletos)}`}
            </p>
          )}
          {!inadimplencia && opcoes?.habilitado && (!remetente || !modelo) && (
            <p className="text-sm text-muted-foreground">Volte à seleção para escolher o número remetente e o modelo da mensagem.</p>
          )}
          {!inadimplencia && opcoes?.agendamento && (
            <fieldset className="space-y-3 rounded-lg border px-3 pb-3">
              <legend className="px-1 text-sm font-medium">Quando enviar</legend>
              <div className="flex flex-wrap gap-x-5 gap-y-2">
                {[false, true].map(modoAgendado => (
                  <Label key={String(modoAgendado)} className="flex items-center gap-2">
                    <input type="radio" name="modo-envio" className="accent-primary"
                      checked={agendar === modoAgendado} disabled={envioIniciado || validandoBoletos}
                      onChange={() => {
                        setAgendar(modoAgendado);
                        setParcelasEscolhidas({});
                        setBoletosValidados([]);
                        setErroEnvio("");
                      }} />
                    {modoAgendado ? "Agendar envio" : "Enviar agora"}
                  </Label>
                ))}
              </div>
              {agendar && <>
                <Label htmlFor="data-envio">Data e hora do envio (horário de Brasília)</Label>
                <Input id="data-envio" type="datetime-local" value={horario} disabled={envioIniciado}
                  onChange={(event) => {
                    setHorario(event.target.value);
                    setParcelasEscolhidas({});
                    setErroEnvio("");
                  }} />
              </>}
            </fieldset>
          )}
          {comBoleto && vencimentoBoleto && (
            <p className="rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm text-muted-foreground">
              Cada boleto marcado gera uma mensagem com um PDF. Selecione os boletos com vencimento em {formatarData(vencimentoBoleto)}. O texto deste modelo informa que o boleto também foi enviado por e-mail.
            </p>
          )}
          <ul className={inadimplencia ? "divide-y" : "space-y-2"}>
            {selecao.map((cliente) => (
              <li key={cliente.id} className={inadimplencia ? "py-3" : "rounded-lg border bg-card p-3"}>
                <p className="font-medium">{cliente.nome} · {moeda.format(Number(cliente.saldo))}</p>
                {comBoleto ? (
                  <div className="mt-2 space-y-1">
                    {parcelasElegiveis(cliente).length ? (
                      <fieldset className="space-y-2">
                        <legend className="text-sm font-medium">Boletos a enviar</legend>
                        {parcelasElegiveis(cliente).map(item => (
                          <label key={chaveParcela(item)} className="flex items-start gap-2 rounded border p-2 text-sm">
                            <input type="checkbox" className="mt-1 accent-primary"
                              checked={estaMarcada(cliente, item)}
                              disabled={envioIniciado || validandoBoletos || parcelasElegiveis(cliente).length === 1}
                              onChange={event => marcarParcela(cliente, item, event.target.checked)} />
                            <span>Título {item.titulo} · Parcela {item.parcela} · {moeda.format(Number(item.saldo))}</span>
                          </label>
                        ))}
                      </fieldset>
                    ) : <p className="text-sm text-destructive">{vencimentoBoleto
                      ? "Nenhuma parcela vence nessa data. Retire este cliente da seleção."
                      : "Escolha a data e hora do envio para selecionar a parcela."}</p>}
                    {parcelasEscolhidasDoCliente(cliente).length > 0 && (
                      <p className="text-sm text-muted-foreground">
                        {parcelasEscolhidasDoCliente(cliente).length} para envio · {cliente.parcelas.length - parcelasEscolhidasDoCliente(cliente).length} fora deste envio
                      </p>
                    )}
                    {boletosValidados.filter(item => item.id === cliente.id).map(item => (
                      <p key={chaveResultado(item)} className={item.detalhe ? "text-sm text-destructive" : "text-sm text-muted-foreground"}>
                        {item.boleto && `Título ${item.boleto.titulo}, parcela ${item.boleto.parcela} · `}
                        {item.detalhe || "Segunda via disponível no Sienge"}
                      </p>
                    ))}
                  </div>
                ) : <ul className="mt-1 text-sm text-muted-foreground">
                  {cliente.parcelas.map((parcela) => (
                    <li key={`${parcela.titulo}-${parcela.parcela}`}>
                      Título {parcela.titulo}, parcela {parcela.parcela} · {formatarData(parcela.vencimento)} · {moeda.format(Number(parcela.saldo))}
                    </li>
                  ))}
                </ul>}
              </li>
            ))}
          </ul>
          {opcoes?.habilitado && remetente && modelo && (
            <form id="confirmar-cobranca" onSubmit={enviarSelecionados} className="space-y-3 border-t pt-4">
              {opcoes.resposta_automatica && (
                <div className="space-y-2 rounded-md border p-3">
                  <Label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      className="accent-primary"
                      checked={responderAutomaticamente}
                      disabled={envioIniciado}
                      onChange={(event) => setResponderAutomaticamente(event.target.checked)}
                    />
                    Enviar resposta automática se o cliente responder
                  </Label>
                  {responderAutomaticamente && (
                    <>
                      <Label htmlFor="texto-resposta-automatica">Texto da resposta automática</Label>
                      <textarea
                        id="texto-resposta-automatica"
                        className="w-full rounded-md border bg-background p-2 text-sm"
                        rows={4}
                        maxLength={1000}
                        required
                        disabled={envioIniciado}
                        value={textoResposta}
                        onChange={(event) => setTextoResposta(event.target.value)}
                      />
                      <p className="text-xs text-muted-foreground">O aviso é enviado uma vez por cobrança pelo mesmo número.</p>
                    </>
                  )}
                </div>
              )}
              {comBoleto && !agendar && !envioIniciado && (
                <Button
                  type="button"
                  variant="outline"
                  disabled={validandoBoletos || !todosComParcela}
                  onClick={validarBoletos}
                >
                  {validandoBoletos ? "Conferindo boletos…" : "Conferir boletos no Sienge"}
                </Button>
              )}
              {comBoleto && <p className="text-sm font-medium">{totalEnvios} mensagem(ns) com boleto na seleção.</p>}
              {agendar && !avisoAgendamento && <p className="text-sm text-muted-foreground">
                As parcelas serão conferidas no Sienge no horário marcado.
              </p>}
              {avisoAgendamento && <p role="status" className="text-sm font-medium">{avisoAgendamento}</p>}
              {podeConfirmar && (
                <>
                  <Label htmlFor="chave-envio">Chave de autorização de envio</Label>
                  <Input id="chave-envio" type="password" autoComplete="off" required value={chaveEnvio}
                    disabled={enviando} onChange={(event) => setChaveEnvio(event.target.value)} />
                  {inadimplencia && confirmarEnvio}
                </>
              )}
              {erroEnvio && <p role="alert" className="text-sm text-destructive">{erroEnvio}</p>}
              {resultados.length > 0 && (
                <ul className="space-y-1 text-sm" aria-label="Resultado dos envios">
                  {resultados.map(item => (
                    <li key={chaveResultado(item)}>
                      {selecao.find(cliente => cliente.id === item.id)?.nome}
                      {item.boleto && ` · Título ${item.boleto.titulo}, parcela ${item.boleto.parcela}`}
                      {" · "}{statusEnvio[item.status] ?? item.status}
                      {item.detalhe && ` · ${item.detalhe}`}
                    </li>
                  ))}
                </ul>
              )}
            </form>
          )}
          </div>
          {!inadimplencia && (
            <footer className="flex shrink-0 flex-wrap justify-end gap-2 border-t bg-card px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:px-6">
              <Button type="button" variant="outline" disabled={enviando || validandoBoletos}
                onClick={() => setRevisar(false)}>Voltar à seleção</Button>
              {podeConfirmar && confirmarEnvio}
            </footer>
          )}
        </PainelRevisao>
      </Revisao>
    </section>
  );
}
