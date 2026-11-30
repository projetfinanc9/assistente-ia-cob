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
import { Paperclip, RefreshCw, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

interface EnvioZenvia {
  lote_id: string;
  cliente_id: string;
  remetente: string;
  modelo: string;
  modelo_nome: string | null;
  mensagem_id: string | null;
  criado_em: string;
  ultimas_respostas?: { texto: string | null; recebido_em: string }[];
  dados_mensagem?: {
    cliente: string;
    telefone: string;
    texto: string | null;
    campos: Record<string, string>;
    anexo: { titulo: string; parcela: string } | null;
  } | null;
}

interface RespostasZenvia {
  resposta_automatica: string | null;
  aviso_status: "processando" | "aceito" | "incerto" | "recusado" | null;
  aviso_em: string | null;
  respostas: { id: string; texto: string | null; recebido_em: string }[];
}

const statusAviso = {
  processando: "Envio em processamento",
  aceito: "Aceito pela Zenvia",
  incerto: "Envio sem confirmação",
  recusado: "Recusado pela Zenvia",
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
  const [busca, setBusca] = useState("");
  const [buscaAtiva, setBuscaAtiva] = useState("");
  const [empresas, setEmpresas] = useState<{ id: string; nome: string }[]>([]);
  const [empresaAtiva, setEmpresaAtiva] = useState("");
  const [detalhes, setDetalhes] = useState<EnvioZenvia | null>(null);
  const [respostas, setRespostas] = useState<RespostasZenvia | null>(null);
  const [erroRespostas, setErroRespostas] = useState(false);

  const abrirDetalhes = (envio: EnvioZenvia) => {
    setRespostas(null);
    setErroRespostas(false);
    setDetalhes(envio);
  };

  useEffect(() => {
    if (!detalhes) return;
    const controlador = new AbortController();
    const lote = encodeURIComponent(detalhes.lote_id);
    const cliente = encodeURIComponent(detalhes.cliente_id);
    fetch(`${API_URL}/zenvia/cobranca-manual/historico/${lote}/${cliente}/respostas`, {
      headers: { "X-Zenvia-Preview-Key": chave.trim() },
      cache: "no-store",
      signal: controlador.signal,
    }).then(async (resposta) => {
      if (!resposta.ok) throw new Error();
      const dados = await resposta.json();
      if (!controlador.signal.aborted) setRespostas(dados);
    }).catch(() => {
      if (!controlador.signal.aborted) setErroRespostas(true);
    });
    return () => controlador.abort();
  }, [chave, detalhes]);

  const consultar = async (numeroPagina: number, termo = buscaAtiva, empresa = empresaAtiva) => {
    setCarregando(true);
    setErro("");
    try {
      const resposta = await fetch(`${API_URL}/zenvia/cobranca-manual/historico`, {
        method: "POST",
        headers: { "X-Zenvia-Preview-Key": chave.trim(), "Content-Type": "application/json" },
        body: JSON.stringify({ pagina: numeroPagina, busca: termo, remetente: empresa }),
        cache: "no-store",
      });
      if (resposta.status === 401) {
        setEnvios(null);
        setChave("");
        setBusca("");
        setBuscaAtiva("");
        setEmpresaAtiva("");
        setErro("Chave de acesso inválida.");
        return;
      }
      if (!resposta.ok) throw new Error();

      const dados = await resposta.json();
      setEnvios(dados.historico);
      setTemProxima(dados.tem_proxima);
      setPagina(numeroPagina);
      setBuscaAtiva(termo);
      setEmpresas(dados.empresas ?? []);
      setEmpresaAtiva(empresa);
    } catch {
      setErro("Não foi possível consultar os envios da Zenvia. Tente novamente.");
    } finally {
      setCarregando(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Mensagens enviadas pela Zenvia</CardTitle>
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
            <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
              event.preventDefault();
              void consultar(1, busca.trim());
            }}>
              <div className="min-w-52 space-y-1">
                <Label htmlFor="empresa-historico">Empresa remetente</Label>
                <select
                  id="empresa-historico"
                  className="block h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={empresaAtiva}
                  disabled={carregando}
                  onChange={(event) => void consultar(1, busca.trim(), event.target.value)}
                >
                  <option value="">Todas as empresas</option>
                  {empresas.map((empresa) => <option key={empresa.id} value={empresa.id}>{empresa.nome}</option>)}
                </select>
              </div>
              <div className="min-w-52 flex-1 space-y-1">
                <Label htmlFor="buscar-envio-zenvia">Buscar mensagens</Label>
                <Input
                  id="buscar-envio-zenvia"
                  placeholder="Cliente, telefone ou mensagem"
                  value={busca}
                  maxLength={120}
                  onChange={(event) => setBusca(event.target.value)}
                />
              </div>
              <Button type="submit" disabled={carregando}>
                <Search className="mr-2 h-4 w-4" /> Buscar
              </Button>
              {(buscaAtiva || empresaAtiva) && (
                <Button type="button" variant="ghost" disabled={carregando} onClick={() => {
                  setBusca("");
                  void consultar(1, "", "");
                }}>Limpar filtros</Button>
              )}
              <Button type="button" variant="outline" disabled={carregando} onClick={() => consultar(1)}>
                <RefreshCw className="mr-2 h-4 w-4" />
                {carregando ? "Consultando…" : "Atualizar envios"}
              </Button>
            </form>
            <p className="text-sm text-muted-foreground">O aceite indica que a Zenvia recebeu o pedido de envio.</p>
            {envios.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Data e hora</TableHead>
                    <TableHead>Cliente</TableHead>
                    <TableHead>Telefone</TableHead>
                    <TableHead>Mensagem</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Respostas recebidas</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {envios.map((envio) => {
                    const ultimaResposta = envio.ultimas_respostas?.[0];
                    return (
                    <TableRow key={`${envio.lote_id}-${envio.cliente_id}`}>
                      <TableCell className="whitespace-nowrap">{horarioEnvio.format(new Date(envio.criado_em))}</TableCell>
                      <TableCell>{envio.dados_mensagem?.cliente || `Cliente #${envio.cliente_id}`}</TableCell>
                      <TableCell className="whitespace-nowrap">{envio.dados_mensagem?.telefone || "—"}</TableCell>
                      <TableCell>
                        <Button variant="link" type="button" className="block h-auto max-w-[32rem] truncate px-0 text-left"
                          onClick={() => abrirDetalhes(envio)}>
                          {envio.modelo_nome || "Ver mensagem"}
                        </Button>
                        {envio.dados_mensagem?.texto && (
                          <p className="max-w-[32rem] truncate text-sm text-muted-foreground">{envio.dados_mensagem.texto}</p>
                        )}
                        {envio.dados_mensagem?.anexo && (
                          <p className="mt-1 flex items-center gap-1 text-xs text-muted-foreground">
                            <Paperclip className="h-3 w-3" /> Boleto PDF
                          </p>
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant="secondary">Aceito pela Zenvia</Badge>
                      </TableCell>
                      <TableCell className="min-w-48">
                        {ultimaResposta ? (
                          <>
                            <Button variant="link" type="button" className="h-auto max-w-64 justify-start whitespace-normal px-0 text-left"
                              onClick={() => abrirDetalhes(envio)}>
                              <span className="line-clamp-2 break-words">{ultimaResposta.texto || "Mensagem sem texto"}</span>
                            </Button>
                            <p className="mt-1 text-xs text-muted-foreground">{horarioEnvio.format(new Date(ultimaResposta.recebido_em))}</p>
                          </>
                        ) : <span className="text-sm text-muted-foreground">Sem resposta</span>}
                      </TableCell>
                    </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            ) : <p className="text-sm text-muted-foreground">Nenhuma mensagem encontrada.</p>}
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
        <Dialog open={detalhes !== null} onOpenChange={(aberto) => { if (!aberto) setDetalhes(null); }}>
          {detalhes && (
            <DialogContent className="max-h-[85vh] overflow-auto">
              <DialogHeader>
                <DialogTitle>{detalhes.modelo_nome || "Detalhes da mensagem"}</DialogTitle>
                <DialogDescription>{horarioEnvio.format(new Date(detalhes.criado_em))} · Aceito pela Zenvia</DialogDescription>
              </DialogHeader>
              <dl className="grid gap-2 text-sm sm:grid-cols-2">
                <div><dt className="font-medium">Cliente</dt><dd>{detalhes.dados_mensagem?.cliente || `#${detalhes.cliente_id}`}</dd></div>
                <div><dt className="font-medium">Telefone</dt><dd>{detalhes.dados_mensagem?.telefone || "—"}</dd></div>
                <div><dt className="font-medium">Remetente</dt><dd>{detalhes.remetente}</dd></div>
                {detalhes.mensagem_id && (
                  <div><dt className="font-medium">ID Zenvia</dt><dd className="break-all">{detalhes.mensagem_id}</dd></div>
                )}
              </dl>
              {detalhes.dados_mensagem?.texto ? (
                <p className="whitespace-pre-wrap break-words rounded-md bg-muted p-3 text-sm">{detalhes.dados_mensagem.texto}</p>
              ) : (
                <div className="space-y-2 text-sm">
                  <p className="text-muted-foreground">O texto completo desta mensagem não está disponível.</p>
                  {detalhes.dados_mensagem && Object.entries(detalhes.dados_mensagem.campos).map(([campo, valor]) => (
                    <p key={campo}><strong>{campo}</strong> · {valor}</p>
                  ))}
                </div>
              )}
              {detalhes.dados_mensagem?.anexo && (
                <p className="flex items-center gap-2 text-sm">
                  <Paperclip className="h-4 w-4" /> Boleto PDF · Título {detalhes.dados_mensagem.anexo.titulo}, parcela {detalhes.dados_mensagem.anexo.parcela}
                </p>
              )}
              <section className="space-y-3 border-t pt-3 text-sm">
                <h3 className="font-medium">Respostas recebidas</h3>
                {!respostas && (
                  <p className="text-muted-foreground">
                    {erroRespostas ? "Não foi possível carregar as respostas." : "Consultando respostas…"}
                  </p>
                )}
                {respostas?.respostas.length === 0 && (
                  <p className="text-muted-foreground">Nenhuma resposta registrada.</p>
                )}
                {respostas?.respostas.map((mensagem) => (
                  <div key={mensagem.id} className="rounded-md bg-muted p-3">
                    <p className="mb-1 text-xs text-muted-foreground">{horarioEnvio.format(new Date(mensagem.recebido_em))}</p>
                    <p className="whitespace-pre-wrap break-words">{mensagem.texto || "Mensagem sem texto."}</p>
                  </div>
                ))}
                {respostas?.resposta_automatica && (
                  <div className="space-y-1">
                    <h3 className="font-medium">Resposta automática</h3>
                    <p className="whitespace-pre-wrap break-words">{respostas.resposta_automatica}</p>
                    <p className="text-muted-foreground">
                      {respostas.aviso_status ? statusAviso[respostas.aviso_status] : "Aguardando resposta do cliente"}
                      {respostas.aviso_em && ` · ${horarioEnvio.format(new Date(respostas.aviso_em))}`}
                    </p>
                  </div>
                )}
              </section>
            </DialogContent>
          )}
        </Dialog>
      </CardContent>
    </Card>
  );
};

const History = () => (
  <div className="p-6 space-y-6">
    <h1 className="text-3xl font-bold">Histórico de Cobranças</h1>
    <HistoricoZenvia />
  </div>
);

export default History;
