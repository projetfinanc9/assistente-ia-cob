# Laca Financeiro

Painel de cobranças da Laca Engenharia. A equipe financeira consulta parcelas e títulos em aberto no Sienge, revisa os destinatários e envia lembretes ou avisos de inadimplência pelo WhatsApp via Zenvia.

[Abrir o Laca Financeiro](https://laca-financeiro.vercel.app)

## Funcionalidades

- Consulta de parcelas por empreendimento, centro de custo e período de vencimento.
- Painel de inadimplência para consulta de títulos em atraso.
- Revisão de destinatários e parcelas antes do envio, com conferência de boletos em PDF no Sienge quando o modelo prevê anexo.
- Envio imediato ou agendado de cobranças por WhatsApp, conforme a configuração do serviço.
- Histórico de mensagens e respostas recebidas, com filtro por empresa remetente e busca. O aceite da Zenvia indica que a plataforma recebeu o pedido de envio.
- Resposta automática opcional às mensagens recebidas, conforme a configuração da cobrança.

## Tecnologias

- Frontend em React, TypeScript, Vite, Tailwind CSS e shadcn/ui, publicado na Vercel.
- Backend em Python e FastAPI, publicado no Render.
- Supabase para persistência de dados, Sienge para consulta financeira e Zenvia para mensagens de WhatsApp.

## Como executar localmente

### Frontend

```sh
npm ci
npm run dev
```

### Backend

```sh
cd backend
python -m pip install -r requirements.txt
python main.py
```

Configure as variáveis de ambiente conforme o [arquivo de exemplo](.env.example) e o ambiente de desenvolvimento. Mantenha as credenciais das integrações fora do código e do controle de versão.
