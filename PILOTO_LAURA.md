# Piloto local da Laura

O simulador não inicializa main.py, não carrega a configuração de produção e chama conversar com usar_ia=False. São duas parcelas fictícias da empresa 58. Não há identidade validada, envio ao WhatsApp, consulta ao ERP, geração de PDF, registro de promessa ou baixa. A troca de perfil na interface é ilustrativa. Os testes Python exercitam o webhook real da aplicação em memória com dependências simuladas.

Para reabrir neste computador, execute no PowerShell a partir de laca-financeiro

    node node_modules/vite/bin/vite.js build --mode laura --outDir .dist-laura
    $env:PYTHONPATH=(Resolve-Path .venv-laura).Path
    & "$env:USERPROFILE\AppData\Local\Programs\Python\Python312\python.exe" backend/simulador_laura.py

Acesse http://127.0.0.1:5861 e encerre com Ctrl+C. O diretório .venv-laura é um destino local do pip, com fastapi==0.115.2, httpx==0.27.2, postgrest==0.16.11, requests==2.32.3, tzdata, cryptography e uvicorn==0.30.6. Com o mesmo PYTHONPATH, execute python -m unittest discover -s tests dentro de backend.

O modo de webhook laura58 é opcional e desligado por padrão. Antes de qualquer ativação, separar o ambiente, conferir o remetente e definir um único telefone autorizado. A seleção desse modo substitui outros modos do chatbot na mesma instância. Ele exige LACA_CHATBOT_ATIVO, LACA_CHATBOT_MODO, LACA_CHATBOT_CANAIS com empresa 58, LACA_CHATBOT_TELEFONES_PILOTO, LACA_CHATBOT_SEGREDO, LACA_LAURA_ATIVA, LACA_LAURA_REMETENTE e as credenciais existentes do webhook. Não habilitar em produção durante os testes. LACA_LAURA_OPENAI_KEY é opcional e habilita a API apenas para perguntas que as regras locais não reconhecem. O modelo recebe a pergunta e o assunto anterior. Nunca envie dados reais no piloto.

## Canais locais

Na porta 5861, o formulário propõe os nomes, remetentes e centros de VINCULOS_EMPREENDIMENTOS. Empresa 58 e centro 130 ficam em um cenário fictício separado. Os rascunhos ficam no armazenamento local do navegador. A simulação usa as mesmas parcelas fictícias em todos os canais. Não publique esses rascunhos como dados confirmados.

O webhook multicanal possui configuração independente, sem ativação pelo navegador. LACA_LAURA_CANAIS aceita um mapa JSON de até cinco remetentes com empresa, empreendimento e centro (inteiros positivos), ativo (booleano) e piloto (telefone de teste com DDI em texto). Exige LACA_LAURA_ATIVA=1, o telefone exato definido no canal, segredo e credenciais do webhook. O modo multicanal da Laura é independente da lista e do interruptor do chatbot anterior. Defina LACA_LAURA_ATIVA=0 para parar a Laura e aplique a configuração no Render. A inicialização reserva no banco um teste da OpenAI com saudação fictícia, sem envio pelo WhatsApp. Se não houver vínculo de piloto válido, o fluxo anterior permanece responsável. As sessões usam remetente, telefone e os três códigos. O piloto não consulta o ERP e não emite documentos.
