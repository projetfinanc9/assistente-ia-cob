import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Search, Loader2, X, FileText, FileSpreadsheet, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Label } from "@/components/ui/label";
import { formatDistanceToNow, format } from "date-fns";
import { ptBR } from "date-fns/locale";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

interface EnvioZenvia {
  lote_id: string;
  cliente_id: string;
  remetente: string;
  modelo: string;
  modelo_nome: string | null;
  status: "processando" | "aceito" | "recusado" | "incerto";
  mensagem_id: string | null;
  detalhe: string | null;
  criado_em: string;
}

const statusZenvia = {
  processando: "Processando",
  aceito: "Aceito pela Zenvia",
  recusado: "Recusado pela Zenvia",
  incerto: "Envio sem confirmação",
};

const horarioEnvio = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "America/Sao_Paulo",
});

const HistoricoZenvia = () => {
  const [chave, setChave] = useState("");
  const [envios, setEnvios] = useState<EnvioZenvia[] | null>(null);
  const [pagina, setPagina] = useState(1);
  const [temProxima, setTemProxima] = useState(false);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState("");

  const consultar = async (numeroPagina: number) => {
    setCarregando(true);
    setErro("");
    try {
      const resposta = await fetch(`${API_URL}/zenvia/cobranca-manual/historico?pagina=${numeroPagina}`, {
        headers: { "X-Zenvia-Preview-Key": chave.trim() },
        cache: "no-store",
      });
      if (resposta.status === 401) {
        setEnvios(null);
        setChave("");
        setErro("Chave de acesso inválida.");
        return;
      }
      if (!resposta.ok) throw new Error();

      const dados = await resposta.json();
      setEnvios(dados.historico);
      setTemProxima(dados.tem_proxima);
      setPagina(numeroPagina);
    } catch {
      setErro("Não foi possível consultar os envios da Zenvia. Tente novamente.");
    } finally {
      setCarregando(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Envios manuais pela Zenvia</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {envios === null ? (
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              void consultar(1);
            }}
          >
            <div className="space-y-1">
              <Label htmlFor="chave-historico-zenvia">Chave de acesso da cobrança</Label>
              <Input
                id="chave-historico-zenvia"
                type="password"
                value={chave}
                onChange={(event) => setChave(event.target.value)}
                autoComplete="current-password"
                disabled={carregando}
                required
              />
            </div>
            <Button type="submit" disabled={carregando || !chave.trim()}>
              {carregando ? "Consultando…" : "Consultar envios"}
            </Button>
          </form>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="outline" disabled={carregando} onClick={() => consultar(1)}>
                <RefreshCw className="mr-2 h-4 w-4" />
                {carregando ? "Consultando…" : "Atualizar envios"}
              </Button>
              <p className="text-sm text-muted-foreground">
                O aceite indica que a Zenvia recebeu o pedido de envio. Entrega, leitura e respostas ainda não são exibidas.
              </p>
            </div>
            {envios.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Data e hora</TableHead>
                    <TableHead>Cliente (ID Sienge)</TableHead>
                    <TableHead>Remetente</TableHead>
                    <TableHead>Modelo de mensagem</TableHead>
                    <TableHead>Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {envios.map((envio) => (
                    <TableRow key={`${envio.lote_id}-${envio.cliente_id}`}>
                      <TableCell className="whitespace-nowrap">{horarioEnvio.format(new Date(envio.criado_em))}</TableCell>
                      <TableCell>{envio.cliente_id}</TableCell>
                      <TableCell>{envio.remetente}</TableCell>
                      <TableCell>{envio.modelo_nome || envio.modelo}</TableCell>
                      <TableCell>
                        <Badge variant={envio.status === "recusado" ? "destructive" : "secondary"}>
                          {statusZenvia[envio.status]}
                        </Badge>
                        {envio.detalhe && <p className="mt-1 text-sm">{envio.detalhe}</p>}
                        {envio.mensagem_id && (
                          <p className="mt-1 break-all text-xs text-muted-foreground">ID Zenvia {envio.mensagem_id}</p>
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : <p className="text-sm text-muted-foreground">Nenhum envio manual encontrado nesta página.</p>}
            {(pagina > 1 || temProxima) && (
              <div className="flex items-center gap-3">
                <Button variant="outline" disabled={carregando || pagina === 1} onClick={() => consultar(pagina - 1)}>
                  Anterior
                </Button>
                <span className="text-sm">Página {pagina}</span>
                <Button variant="outline" disabled={carregando || !temProxima} onClick={() => consultar(pagina + 1)}>
                  Próxima
                </Button>
              </div>
            )}
          </>
        )}
        {erro && <p role="alert" className="text-sm text-destructive">{erro}</p>}
      </CardContent>
    </Card>
  );
};

interface CobrancaHistory {
  id: string;
  cliente: string;
  telefone: string;
  data: string;
  status: string;
  mensagem: string;
  vencimento?: string;
  valor?: number;
  tipo_envio?: string;
  titulo_id?: number;
  parcela_id?: number;
  dias_antes?: number;
  erro_mensagem?: string;
  cliente_id?: string;
}

const History = () => {
  const [histories, setHistories] = useState<CobrancaHistory[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedHistory, setSelectedHistory] = useState<CobrancaHistory | null>(null);
  const [dataInicio, setDataInicio] = useState("");
  const [dataFim, setDataFim] = useState("");
  const [updating, setUpdating] = useState(false);
  const [resending, setResending] = useState(false);
  const [updatingAll, setUpdatingAll] = useState(false);

  useEffect(() => {
    loadHistories();
  }, []);

  const buildParams = () => {
    const p = new URLSearchParams();
    if (dataInicio) p.append("data_inicio", dataInicio);
    if (dataFim) p.append("data_fim", dataFim);
    if (searchTerm) p.append("cliente", searchTerm);
    return p.toString();
  };

  const loadHistories = async () => {
    setLoading(true);
    try {
      const qs = buildParams();
      const response = await fetch(`${API_URL}/cobranca-historico${qs ? `?${qs}` : ""}`);
      const data = await response.json();
      setHistories(data.historico || []);
    } catch (error) {
      console.error("Erro ao carregar histórico:", error);
    } finally {
      setLoading(false);
    }
  };

  const exportar = (formato: "pdf" | "excel") => {
    const qs = buildParams();
    window.open(`${API_URL}/cobranca-historico/export/${formato}${qs ? `?${qs}` : ""}`, "_blank");
  };

  const limparFiltros = () => {
    setDataInicio("");
    setDataFim("");
    setSearchTerm("");
    setTimeout(loadHistories, 0);
  };

  const atualizarCliente = async () => {
    if (!selectedHistory?.cliente_id && !selectedHistory?.cliente) {
      console.error("cliente_id e cliente não encontrados:", selectedHistory);
      alert("Cliente não encontrado");
      return;
    }
    
    console.log("Iniciando atualização do cliente - ID:", selectedHistory.cliente_id, "Nome:", selectedHistory.cliente, "Histórico:", selectedHistory.id);
    setUpdating(true);
    try {
      let url = `${API_URL}/atualizar-cliente-sienge`;
      const params = new URLSearchParams();
      if (selectedHistory.cliente_id) {
        params.append("cliente_id", selectedHistory.cliente_id);
      } else {
        params.append("cliente_nome", selectedHistory.cliente);
      }
      params.append("historico_id", selectedHistory.id);
      url += `?${params.toString()}`;
      
      console.log("URL da requisição:", url);
      const response = await fetch(url, {
        method: "POST"
      });
      const data = await response.json();
      console.log("Resposta do servidor:", data);
      
      if (data.status === "success") {
        // Verificar se o cliente tem telefone
        const cliente = data.cliente;
        const phones = cliente.phones || [];
        console.log("Telefones do cliente:", phones);
        
        if (phones.length === 0) {
          alert("Dados do cliente atualizados, mas ainda não possui telefone cadastrado. Verifique no Sienge.");
        } else {
          alert("Dados do cliente atualizados com sucesso!");
        }
        // Fechar modal primeiro para limpar estado
        setSelectedHistory(null);
        // Pequeno delay para garantir que o modal fechou
        setTimeout(() => {
          loadHistories();
        }, 100);
      } else {
        alert(`Erro ao atualizar cliente: ${data.message}`);
      }
    } catch (error) {
      console.error("Erro ao atualizar cliente:", error);
      alert("Erro ao atualizar cliente");
    } finally {
      setUpdating(false);
    }
  };

  const reenviarCobranca = async () => {
    if (!selectedHistory?.id) return;
    
    setResending(true);
    try {
      const response = await fetch(`${API_URL}/reenviar-cobranca?historico_id=${selectedHistory.id}`, {
        method: "POST"
      });
      const data = await response.json();
      
      if (data.status === "success") {
        alert("Cobrança reenviada com sucesso!");
        loadHistories();
        setSelectedHistory(null);
      } else {
        alert(`Erro ao reenviar cobrança: ${data.message}`);
      }
    } catch (error) {
      console.error("Erro ao reenviar cobrança:", error);
      alert("Erro ao reenviar cobrança");
    } finally {
      setResending(false);
    }
  };

  const atualizarTodosClientes = async () => {
    if (!confirm("Deseja atualizar todos os clientes com dados do Sienge? Isso pode levar alguns minutos.")) {
      return;
    }
    
    setUpdatingAll(true);
    try {
      const response = await fetch(`${API_URL}/atualizar-todos-clientes-sienge`, {
        method: "POST"
      });
      const data = await response.json();
      
      if (data.status === "success") {
        alert(`Atualização concluída: ${data.total_atualizados}/${data.total_clientes} clientes atualizados.`);
        loadHistories();
      } else {
        alert(`Erro ao atualizar clientes: ${data.message}`);
      }
    } catch (error) {
      console.error("Erro ao atualizar todos os clientes:", error);
      alert("Erro ao atualizar todos os clientes");
    } finally {
      setUpdatingAll(false);
    }
  };

  const filteredHistories = histories.filter(
    (h) =>
      h.cliente.toLowerCase().includes(searchTerm.toLowerCase()) ||
      h.telefone.includes(searchTerm)
  );

  const getStatusBadge = (status: string) => {
    const variants: Record<string, "default" | "destructive" | "secondary" | "outline"> = {
      enviado: "default",
      erro: "destructive",
      pendente: "outline",
    };

    const labels: Record<string, string> = {
      enviado: "Enviado",
      erro: "Erro",
      pendente: "Pendente",
    };

    return (
      <Badge variant={variants[status] || "secondary"}>
        {labels[status] || status}
      </Badge>
    );
  };

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-3xl font-bold mb-2">Histórico de Cobranças</h1>
        <p className="text-muted-foreground">
          Consulte todos os envios de cobrança via WhatsApp
        </p>
      </div>

      <HistoricoZenvia />

      <Card>
        <CardHeader>
          <CardTitle>Histórico de envios anteriores</CardTitle>
          <div className="flex flex-wrap items-end gap-3 mt-4">
            <div className="flex flex-col gap-1">
              <Label htmlFor="data-inicio" className="text-xs">Data início</Label>
              <Input id="data-inicio" type="date" value={dataInicio} onChange={(e) => setDataInicio(e.target.value)} className="w-40" />
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="data-fim" className="text-xs">Data fim</Label>
              <Input id="data-fim" type="date" value={dataFim} onChange={(e) => setDataFim(e.target.value)} className="w-40" />
            </div>
            <div className="flex flex-col gap-1 flex-1 min-w-[200px]">
              <Label htmlFor="cliente" className="text-xs">Cliente / Telefone</Label>
              <div className="flex items-center gap-2">
                <Search className="h-4 w-4 text-muted-foreground" />
                <Input
                  id="cliente"
                  placeholder="Buscar por cliente, telefone..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                />
              </div>
            </div>
            <Button onClick={loadHistories}>Filtrar</Button>
            <Button variant="outline" onClick={limparFiltros}>Limpar</Button>
            <Button variant="outline" onClick={atualizarTodosClientes} disabled={updatingAll}>
              {updatingAll ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <RefreshCw className="h-4 w-4 mr-2" />}
              Atualizar Todos
            </Button>
            <Button variant="outline" onClick={() => exportar("pdf")}>
              <FileText className="h-4 w-4 mr-2" /> PDF
            </Button>
            <Button variant="outline" onClick={() => exportar("excel")}>
              <FileSpreadsheet className="h-4 w-4 mr-2" /> Excel
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="flex justify-center py-8">
              <Loader2 className="h-8 w-8 animate-spin text-primary" />
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Data/Hora</TableHead>
                  <TableHead>Cliente</TableHead>
                  <TableHead>Telefone</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Mensagem</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {filteredHistories.length === 0 ? (
                  <TableRow>
                    <TableCell
                      colSpan={5}
                      className="text-center py-8 text-muted-foreground"
                    >
                      {searchTerm
                        ? "Nenhum resultado encontrado"
                        : "Nenhum envio registrado ainda"}
                    </TableCell>
                  </TableRow>
                ) : (
                  filteredHistories.map((history) => (
                    <TableRow 
                      key={history.id} 
                      className="cursor-pointer hover:bg-muted/50"
                      onClick={() => setSelectedHistory(history)}
                    >
                      <TableCell className="text-sm">
                        {formatDistanceToNow(new Date(history.data), {
                          addSuffix: true,
                          locale: ptBR,
                        })}
                      </TableCell>
                      <TableCell className="font-medium">{history.cliente}</TableCell>
                      <TableCell className="font-mono text-sm">{history.telefone}</TableCell>
                      <TableCell>{getStatusBadge(history.status)}</TableCell>
                      <TableCell className="text-sm max-w-md truncate">
                        {history.mensagem}
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Modal de Detalhes */}
      {selectedHistory && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <Card className="w-full max-w-2xl max-h-[90vh] overflow-y-auto">
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>Detalhes da Cobrança</CardTitle>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => setSelectedHistory(null)}
                >
                  <X className="h-4 w-4" />
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-sm font-medium text-muted-foreground">Cliente</p>
                  <p className="font-semibold">{selectedHistory.cliente}</p>
                </div>
                <div>
                  <p className="text-sm font-medium text-muted-foreground">Telefone</p>
                  <p className="font-mono">{selectedHistory.telefone}</p>
                </div>
                <div>
                  <p className="text-sm font-medium text-muted-foreground">Data/Hora do Envio</p>
                  <p>{format(new Date(selectedHistory.data), "dd/MM/yyyy HH:mm:ss", { locale: ptBR })}</p>
                </div>
                <div>
                  <p className="text-sm font-medium text-muted-foreground">Status</p>
                  {getStatusBadge(selectedHistory.status)}
                </div>
                {selectedHistory.titulo_id && (
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Número do Título</p>
                    <p className="font-mono">{selectedHistory.titulo_id}</p>
                  </div>
                )}
                {selectedHistory.parcela_id && (
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Número da Parcela</p>
                    <p className="font-mono">{selectedHistory.parcela_id}</p>
                  </div>
                )}
                {selectedHistory.vencimento && (
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Vencimento</p>
                    <p>{selectedHistory.vencimento.split('T')[0].split('-').reverse().join('/')}</p>
                  </div>
                )}
                {selectedHistory.valor && (
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Valor</p>
                    <p className="font-semibold">R$ {selectedHistory.valor.toFixed(2)}</p>
                  </div>
                )}
                {selectedHistory.dias_antes !== undefined && (
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Dias Antes/Depois</p>
                    <p>{selectedHistory.dias_antes} dias</p>
                  </div>
                )}
                {selectedHistory.tipo_envio && (
                  <div>
                    <p className="text-sm font-medium text-muted-foreground">Tipo de Envio</p>
                    <p>{selectedHistory.tipo_envio}</p>
                  </div>
                )}
              </div>
              <div>
                <p className="text-sm font-medium text-muted-foreground mb-2">Mensagem Enviada</p>
                <div className="bg-muted p-4 rounded-md text-sm whitespace-pre-wrap">
                  {selectedHistory.mensagem}
                </div>
              </div>
              {selectedHistory.status === "erro" && selectedHistory.erro_mensagem && (
                <div>
                  <p className="text-sm font-medium text-destructive mb-2">Erro</p>
                  <div className="bg-destructive/10 border border-destructive/20 p-4 rounded-md text-sm text-destructive">
                    {selectedHistory.erro_mensagem}
                  </div>
                </div>
              )}
              {selectedHistory.status === "pendente" && selectedHistory.erro_mensagem && (
                <div>
                  <p className="text-sm font-medium text-muted-foreground mb-2">Motivo</p>
                  <div className="bg-muted border border-muted-foreground/20 p-4 rounded-md text-sm">
                    {selectedHistory.erro_mensagem}
                  </div>
                </div>
              )}
              {(selectedHistory.status === "erro" || selectedHistory.status === "pendente") && (
                <div className="flex gap-2 pt-4">
                  <Button 
                    onClick={atualizarCliente} 
                    disabled={updating}
                    variant="outline"
                  >
                    {updating ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : null}
                    Atualizar dados do cliente
                  </Button>
                  <Button 
                    onClick={reenviarCobranca} 
                    disabled={resending}
                  >
                    {resending ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : null}
                    Tentar novamente
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
};

export default History;
