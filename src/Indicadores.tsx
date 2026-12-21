import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bot, Clock3, Headset, Volume2, VolumeX } from "lucide-react";
import { apiFetch, base, usePerfil } from "./acesso";

type Resumo = {
  ativa: boolean;
  pendentes: number;
  resolvidas: number;
  espera: number | null;
  ids?: string[];
};

export function useIndicadores() {
  const { id, pode } = usePerfil();
  return useQuery<Resumo>({
    queryKey: ["indicadores-laura", id],
    enabled: pode("inicio") || pode("atendimento"),
    queryFn: async () => {
      const res = await apiFetch(base + "/zenvia/cobranca-manual/laura/atendimentos/indicadores");
      if (!res.ok) throw Error("Indicadores indisponíveis");
      return res.json();
    },
    staleTime: 10000,
    refetchInterval: 30000,
    refetchIntervalInBackground: true,
    retry: 1,
  });
}

function tocar(ctx: AudioContext) {
  const inicio = ctx.currentTime;
  for (const [i, nota] of [587, 880].entries()) {
    const oscilador = ctx.createOscillator();
    const ganho = ctx.createGain();
    const t = inicio + i * 0.16;
    oscilador.frequency.value = nota;
    ganho.gain.setValueAtTime(0, t);
    ganho.gain.linearRampToValueAtTime(0.1, t + 0.015);
    ganho.gain.exponentialRampToValueAtTime(0.001, t + 0.28);
    oscilador.connect(ganho).connect(ctx.destination);
    oscilador.start(t);
    oscilador.stop(t + 0.3);
  }
}

export function SomChamados() {
  const { data } = useIndicadores();
  const audio = useRef<AudioContext>();
  const ultimos = useRef<Set<string>>();
  const [ativo, ativar] = useState(false);
  const [falha, avisar] = useState(false);
  useEffect(() => () => { void audio.current?.close(); }, []);
  useEffect(() => {
    if (!data?.ids) return;
    const anterior = ultimos.current;
    ultimos.current = new Set(data.ids);
    if (ativo && anterior && data.ids.some(id => !anterior.has(id)) && audio.current) {
      if (audio.current.state === "running") tocar(audio.current);
      else { ativar(false); avisar(true); }
    }
  }, [data, ativo]);

  async function alternar() {
    if (ativo) { ativar(false); return; }
    try {
      const ctx = audio.current ??= new AudioContext();
      await ctx.resume();
      tocar(ctx);
      ativar(true);
      avisar(false);
    } catch { avisar(true); }
  }
  const texto = ativo ? "Som ligado" : falha ? "Som bloqueado" : "Ativar som";
  return <button type="button" aria-label={texto} aria-pressed={ativo} onClick={alternar}
    title="Som para novos chamados nesta aba" className="flex shrink-0 items-center gap-2 rounded-md border border-white/20 px-2 py-1.5 text-xs hover:bg-white/10">
    {ativo ? <Volume2 className="size-4 text-orange-400"/> : <VolumeX className="size-4"/>}
    <span className="hidden md:inline">{texto}</span>
  </button>;
}

export function AtendimentoHoje() {
  const {data, isError} = useIndicadores();
  const tempo = data?.espera;
  const duracao = tempo == null ? "—" : tempo < 60 ? tempo+" s" :
    Math.floor(tempo/60)+" min "+tempo%60+" s";
  const itens = [
    {icone: Headset, nome:"Na fila agora", valor:data?.pendentes, detalhe:"Aguardando atendente"},
    {icone: Bot, nome:"Resolvidos pela Laura", valor:data?.resolvidas, detalhe:"Hoje, sem intervenção humana"},
    {icone: Clock3, nome:"Espera média", valor:duracao, detalhe:"Até a equipe assumir · hoje"},
  ];
  return <section className="rounded-xl border bg-card shadow-sm" aria-label="Atendimento de hoje">
    {isError || !data?.ativa ?
      <p className="px-5 py-4 text-sm text-muted-foreground">{isError ? "Indicadores de atendimento indisponíveis." : data ? "Caixa da Laura desativada." : "Consultando atendimentos…"}</p> :
      <div className="grid divide-y sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {itens.map(({icone:Icone,nome,valor,detalhe})=><div key={nome} className="p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold"><Icone className="size-4 text-orange-600"/>{nome}</h2>
          <p className="my-1 text-2xl font-bold tabular-nums">{valor}</p>
          <small className="text-muted-foreground">{detalhe}</small>
        </div>)}
      </div>}
  </section>;
}
