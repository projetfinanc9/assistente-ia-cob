import { useState } from "react";
import { Link } from "react-router-dom";
import { Bell, CheckCircle, MessageCircle, Send } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { LacaLogo } from "@/components/LacaLogo";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const numero = new Intl.NumberFormat("pt-BR");

type Resumo = {
  tentativas: number;
  aceitas: number;
  com_resposta: number;
  avisos_aceitos: number;
};

const indicadores = [
  { chave: "tentativas", titulo: "Tentativas registradas", detalhe: "Cobranças da integração atual", Icone: Bell },
  { chave: "aceitas", titulo: "Aceitas pela Zenvia", detalhe: "Pedidos de envio aceitos pela API", Icone: CheckCircle },
  { chave: "com_resposta", titulo: "Cobranças com resposta", detalhe: "Envios com pelo menos uma resposta do cliente", Icone: MessageCircle },
  { chave: "avisos_aceitos", titulo: "Respostas automáticas aceitas", detalhe: "Avisos de retorno aceitos pela Zenvia", Icone: Send },
] as const;

const atalhos = [
  { url: "/cobranca-config", titulo: "Abrir Cobrança", detalhe: "Selecionar clientes com parcelas em aberto" },
  { url: "/inadimplencia", titulo: "Abrir Inadimplência", detalhe: "Consultar títulos classificados como inadimplentes" },
  { url: "/history", titulo: "Ver Histórico", detalhe: "Consultar os envios e as respostas dos clientes" },
];

const Dashboard = () => {
  const [chave, setChave] = useState("");
  const [resumo, setResumo] = useState<Resumo | null>(null);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState("");

  const consultar = async (dataInicial = "", dataFinal = "") => {
    if (dataInicial && dataFinal && dataInicial > dataFinal) {
      setErro("A data inicial deve ser anterior ou igual à final.");
      return;
    }
    setCarregando(true);
    setErro("");
    try {
      const parametros = new URLSearchParams();
      if (dataInicial) parametros.set("inicio", dataInicial);
      if (dataFinal) parametros.set("fim", dataFinal);
      const resposta = await fetch(`${API_URL}/zenvia/cobranca-manual/dashboard?${parametros}`, {
        headers: { "X-Zenvia-Preview-Key": chave.trim() },
        cache: "no-store",
      });
      if (resposta.status === 401) {
        setResumo(null);
        setChave("");
        setErro("Chave de acesso inválida.");
        return;
      }
      if (!resposta.ok) throw new Error();
      setResumo(await resposta.json());
    } catch {
      setErro("Não foi possível consultar o resumo de cobranças. Tente novamente.");
    } finally {
      setCarregando(false);
    }
  };

  return (
    <main className="space-y-6 p-6">
      <header className="flex items-center gap-3">
        <LacaLogo className="h-[3.25rem] w-[3.25rem] ring-1 ring-border" />
        <div>
          <h1 className="mb-1 text-3xl font-bold">Laca Financeiro</h1>
          <p className="text-muted-foreground">Central de cobranças e comunicação com clientes</p>
        </div>
      </header>

      <Card>
        <CardContent className="space-y-3 pt-6">
          <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
            event.preventDefault();
            const dados = new FormData(event.currentTarget);
            void consultar(String(dados.get("inicio") ?? ""), String(dados.get("fim") ?? ""));
          }}>
            {resumo ? (
              <>
                <div className="space-y-1">
                  <Label htmlFor="dash-inicio">Data inicial do envio</Label>
                  <Input id="dash-inicio" name="inicio" type="date" />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="dash-fim">Data final do envio</Label>
                  <Input id="dash-fim" name="fim" type="date" />
                </div>
              </>
            ) : (
              <div className="space-y-1">
                <Label htmlFor="dash-chave">Chave de acesso da cobrança</Label>
                <Input id="dash-chave" type="password" autoComplete="current-password"
                  value={chave} onChange={(event) => setChave(event.target.value)} required />
              </div>
            )}
            <Button type="submit" variant="secondary" className="disabled:opacity-75" disabled={carregando || !chave.trim()}>
              {carregando ? "Consultando…" : resumo ? "Aplicar período" : "Consultar Dashboard"}
            </Button>
            {resumo && (
              <Button type="reset" variant="outline" className="border-secondary text-accent-foreground dark:text-secondary"
                disabled={carregando} onClick={() => {
                void consultar();
              }}>Limpar período</Button>
            )}
          </form>
          {erro && <p role="alert" className="text-sm text-destructive">{erro}</p>}
        </CardContent>
      </Card>

      {resumo && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-busy={carregando}>
          {indicadores.map(({ chave: indicador, titulo, detalhe, Icone }) => (
            <Card key={indicador}>
              <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                <CardTitle className="text-sm font-medium">{titulo}</CardTitle>
                <Icone className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">{numero.format(resumo[indicador])}</div>
                <p className="text-xs text-muted-foreground">{detalhe}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Card>
        <CardHeader><CardTitle>Ações rápidas</CardTitle></CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-3">
          {atalhos.map(({ url, titulo, detalhe }) => (
            <Link key={url} to={url} className="block rounded-lg border p-4 transition hover:bg-muted">
              <div className="font-medium">{titulo}</div>
              <div className="text-sm text-muted-foreground">{detalhe}</div>
            </Link>
          ))}
        </CardContent>
      </Card>
    </main>
  );
};

export default Dashboard;
