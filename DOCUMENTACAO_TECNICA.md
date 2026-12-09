# Documentação técnica do Laca Financeiro

O Laca Financeiro é o painel de cobranças da Laca Engenharia. A equipe consulta parcelas e inadimplência no Sienge, revisa os destinatários e envia mensagens de WhatsApp pela Zenvia. O painel reúne o histórico dos envios e os retornos vinculados às cobranças.

## Arquitetura

| Camada | Tecnologia | Responsabilidade |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS e shadcn/ui na Vercel | Dashboard, consulta financeira, revisão, envio e Histórico |
| Backend | Python e FastAPI no Render | Consultar o Sienge, validar parcelas, enviar mensagens pela Zenvia, processar a fila e receber webhooks |
| Persistência | Supabase | Registrar envios, agendamentos, mensagens recebidas e estado da resposta automática |
| Integrações | Sienge e Zenvia | Consultar títulos e boletos, enviar mensagens de WhatsApp e receber respostas |

[Aplicativo publicado](https://laca-financeiro.vercel.app) · [Instruções de execução local](README.md#como-executar-localmente)

## Fluxo de cobrança

1. **Consultar.** A cobrança manual consulta parcelas do centro de custo pela data de vencimento em `/bulk-data/v1/income`. O backend filtra as parcelas com saldo em aberto e agrupa os resultados por cliente. A tela de inadimplência usa a consulta de títulos inadimplentes.
2. **Revisar.** O operador seleciona empreendimento, remetente, modelo, clientes e parcelas. Em modelos com anexo, cada boleto selecionado gera uma mensagem. A conferência consulta a disponibilidade da segunda via no Sienge em `/payment-slip-notification`.
3. **Enviar.** No envio imediato, a tela processa grupos de até cinco clientes. O backend consulta novamente as parcelas, valida a seleção e prepara o boleto antes de chamar a Zenvia. O envio agendado entra em uma fila persistente no Supabase e é conferido pelo executor no horário programado, com fuso `America/Sao_Paulo`.
4. **Acompanhar.** O Histórico permite filtrar pelo remetente e buscar mensagens. O status **Aceito pela Zenvia** indica que o provedor aceitou o pedido de envio. A confirmação de entrega exige um status de entrega do provedor.

## Rotas principais

| Método e rota | Finalidade |
| --- | --- |
| GET `/zenvia/cobranca-manual/clientes` | Listar clientes com parcelas em aberto por centro de custo e vencimento |
| GET `/zenvia/cobranca-manual/inadimplencia` | Consultar clientes inadimplentes |
| POST `/zenvia/cobranca-manual/boletos/validar` | Conferir a disponibilidade dos boletos selecionados |
| POST `/zenvia/cobranca-manual/enviar` | Executar o envio imediato |
| GET / POST `/zenvia/cobranca-manual/agendamentos` | Listar e criar agendamentos |
| POST `/zenvia/cobranca-manual/agendamentos/processar` | Acionar o processamento da fila com chave própria |
| GET / POST `/zenvia/cobranca-manual/historico` | Paginar e pesquisar os envios registrados |
| POST `/zenvia/cobranca-manual/webhook/respostas` | Receber eventos de mensagem da Zenvia |
| GET `/zenvia/cobranca-manual/dashboard` | Consultar indicadores de cobrança do painel |

A lógica de consulta fica em [zenvia_piloto.py](backend/zenvia_piloto.py). O catálogo, a conferência, o envio, o agendamento e as consultas do Histórico ficam em [zenvia_envios.py](backend/zenvia_envios.py).

## Respostas de WhatsApp

O webhook processa eventos `MESSAGE` de entrada (`IN`) do canal WhatsApp. O backend vincula o evento a um envio aceito e grava a resposta, com deduplicação pelo identificador da mensagem. Quando o conteúdo não traz um campo de texto preenchido, o Histórico mostra **Mensagem sem texto**. Isso pode ocorrer com mídia ou outros formatos. O rótulo, sozinho, não permite classificar a intenção do cliente.

Quando habilitado para a cobrança, o aviso automático pode ser disparado por uma mensagem de entrada mesmo sem texto, respeitando a janela de 24 horas e o controle contra avisos duplicados. A regra está em [zenvia_respostas.py](backend/zenvia_respostas.py).

## Dados operacionais

| Tabela | Registros |
| --- | --- |
| `zenvia_envios_manuais` | Destinatários, modelo, dados da mensagem, status de envio e estado do aviso automático |
| `zenvia_agendamentos` | Agendamentos, horário e estado de processamento |
| `zenvia_respostas_manuais` | Mensagens de entrada associadas às cobranças |

As [migrações do Supabase](supabase/migrations) são a referência para o esquema. As rotas antigas de WhatsApp Cloud API e Twilio ainda existem em [main.py](backend/main.py). O fluxo de cobrança descrito nesta página usa a Zenvia.

## Configuração e diagnóstico

- **Render:** configure as credenciais do Sienge e do Supabase, `ZENVIA_API_TOKEN`, `ZENVIA_CATALOGO_WHATSAPP` e as chaves de prévia, envio, webhook e agendamento conforme os recursos ativados. Mantenha credenciais e chaves apenas nas variáveis de ambiente apropriadas.
- **Vercel:** publique o frontend a partir do repositório e configure o ambiente conforme o [arquivo de exemplo](.env.example). Após alterações de integração, valide a consulta e o Histórico no ambiente correspondente.
- **Sienge:** se a busca ou a conferência mostrar que não foi possível obter uma lista válida de parcelas, consulte o consumo de API no Sienge e os logs do backend. O backend pode devolver o mesmo `502` para falha HTTP, timeout ou formato inesperado. Uma lista válida vazia é tratada como consulta sem resultados.
- **Zenvia:** acompanhe os registros do Histórico e os logs do Render para investigar envios recusados ou incertos. Antes de repetir um envio incerto, confirme se o provedor recebeu a tentativa anterior.
