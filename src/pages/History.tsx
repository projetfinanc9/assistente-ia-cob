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
import { RefreshCw } from "lucide-react";
import { useState } from "react";
import { Label } from "@/components/ui/label";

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

const History = () => (
  <div className="p-6 space-y-6">
    <h1 className="text-3xl font-bold">Histórico de Cobranças</h1>
    <HistoricoZenvia />
  </div>
);

export default History;
