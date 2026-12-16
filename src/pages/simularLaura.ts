const falas = {
  vencidas: "Uma parcela de R$ 850,00 venceu em 05/11/2026.",
  proxima: "A próxima parcela vence em 20/12/2026, no valor de R$ 920,00.",
  todas: "Há duas parcelas em aberto. A de R$ 850,00 venceu em 05/11/2026 e a de R$ 920,00 vence em 20/12/2026. Juntas somam R$ 1.770,00.",
  pagamento: "Obrigada por avisar. O financeiro precisa conferir a baixa. Não envie comprovantes neste teste.",
  boleto: "Posso ajudar a localizar a parcela. A emissão de boletos está desativada neste teste.",
  negociar: "Entendo. O financeiro precisa avaliar a proposta. Neste teste não consigo registrar acordos.",
  pausa: "Encerramos esta simulação. Nenhuma alteração foi feita no seu cadastro.",
  inicio: "Posso ajudar com as parcelas em aberto ou com o próximo vencimento. Qual você prefere?"
};
export function simular(mensagem:string, anterior:string, piloto:boolean) {
  const t = mensagem.toLowerCase().trim().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  if (!piloto || (anterior==="pausa" && t!=="reiniciar")) return { assunto:anterior, texto:null };
  const regras: [RegExp,keyof typeof falas][] = [
    [/\b(sair|parar|pare|atendente|humano)\b|numero errado|nao quero receber/,"pausa"],
    [/paguei|pagamento feito|ja pago/,"pagamento"],
    [/negoci|acordo|desconto/,"negociar"],
    [/boleto|segunda via|2ª via/,"boleto"],
    [/proxim|a vencer|quando vence|e a outra/,"proxima"],
    [/atras|vencid|quanto devo/,"vencidas"],
    [/abert|saldo|todas|parcelas|total/,"todas"]
  ];
  const assunto = regras.find(([re])=>re.test(t))?.[1] ??
    (/valor|quanto/.test(t) && (anterior==="vencidas"||anterior==="proxima"||anterior==="todas") ? anterior : "inicio");
  return {assunto, texto:falas[assunto]};
}
