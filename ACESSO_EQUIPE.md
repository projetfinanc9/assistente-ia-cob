# Painel da equipe · ativação em homologação

O painel e a API precisam ser publicados juntos. A nova API exige sessão do Supabase para as telas do painel. O frontend anterior não envia essa sessão. Mantenha as versões anteriores disponíveis para reversão.

## Cadastro inicial

1. Confirme que VITE_SUPABASE_URL e SUPABASE_URL correspondem ao mesmo projeto e que VITE_API_URL aponta para o Render de homologação. No domínio oficial, src/ambiente.ts seleciona o projeto e a chave publicável de produção. Aplique também 20261222000300_proteger_financeiro.sql para restringir tabelas antigas ao backend. Mantenha SUPABASE_KEY e SUPABASE_SERVICE_ROLE_KEY no servidor.
2. Aplique a migração 20261222000100_equipe_laura.sql após 20261201120000_laca_chatbot.sql. Ela cria as tabelas de equipe e arquivo, sem dar acesso direto ao navegador. Em seguida aplique 20261222000200_indicadores_e_autoria.sql antes de atualizar o Render. As permissões por área abrangem todos os empreendimentos. O responsável por um envio agendado é quem criou o agendamento. Registros antigos permanecem sem autoria. O som é opcional e precisa ser ativado na aba aberta. Os indicadores usam o fuso de Brasília e a espera vai da transferência até a primeira atribuição.
3. No Supabase Auth, habilite e-mail, confira a entrega SMTP e permita o endereço exato do painel com a barra final nos redirecionamentos. Use o modelo padrão de link mágico. O funcionário abre o link no navegador onde iniciou o login. O formulário não cria usuários desconhecidos.
4. Crie ou localize o administrador em Authentication → Users. Substitua o endereço no SQL abaixo pelo e-mail dele e confira se voltou exatamente uma linha.

```sql
insert into public.laca_equipe (id,email,permissoes)
select id,lower(email),array['admin'] from auth.users
where lower(email) = 'administrador@example.org'
returning email;
```

Para vincular uma conta já existente no Auth, use o mesmo procedimento com as áreas necessárias no lugar de admin. As opções são inicio, envios, historico, atendimento e chatbot. Admin concede todos os acessos. Início inclui mensagens recentes e seus detalhes. O acesso é por área e se aplica a todos os empreendimentos. Em Configurações → Usuários e permissões, selecione uma conta e desmarque todas as áreas para suspendê-la. As próximas requisições serão recusadas. O cadastro de um usuário novo não dispara convite. Ele solicita o link na página de entrada.

## Verificação antes de publicar

- Confira o login do administrador, a suspensão de uma segunda conta e o acesso direto a rotas restritas. Confira também as políticas de acesso das tabelas financeiras já existentes no Supabase.
- Valide as origens permitidas no Render e o endpoint de produção. A configuração local do Render pode diferir da publicada.
- O webhook Zenvia de respostas, o executor de agendamentos e os links de PDF mantêm a autorização própria. A raiz continua disponível para monitoramento. Revise consumidores antigos de outras rotas, inclusive webhooks legados, que agora exigem sessão. As confirmações de envio continuam usando a chave de envio.
- Para testar a caixa, use LACA_LAURA_CAIXA_ATIVA=1 somente em homologação e mantenha os canais da Laura limitados a telefones de teste. O piloto usa dados fictícios. Sem a variável o painel informa que a caixa está desligada.
- Simule consulta de saldo e depois negociação. Confira o primeiro diálogo no Chatbot e o segundo em Atendimento comercial. Assuma e responda pelo telefone de teste, confira a chegada e encerre. A caixa consulta novamente a cada 30 segundos quando visível e sem rascunho. O arquivo de conversas começa após a migração.
- Antes de ampliar o piloto, valide mensagens simultâneas e anexos. O processamento existente pode ignorar eventos quando uma sessão está ocupada. Os anexos não são exibidos como arquivos no chat. Revise a retenção de mensagens e as regras de cobrança. A separação das telas de envio não elimina automaticamente clientes inadimplentes de uma consulta de parcelas futuras.
- Para reverter, desligue LACA_LAURA_CAIXA_ATIVA e restaure frontend e backend anteriores em conjunto. Preserve os registros das tabelas.
