# Configurar Secrets — Axadinhos Vippe Bot

As credenciais ficam fora do repositório. Não cole tokens no chat, na planilha, no código ou em commits. Streamlit Cloud e GitHub Actions são armazenamentos separados: configurar um não configura o outro.

Amazon Associados e eBay Partner Network não exigem Secrets para importar links que você já gerou nos portais oficiais. O app não chama APIs de afiliados, não raspa páginas e não tenta criar/reconstruir tracking links. Amazon direto precisa de `tag` (ou link oficial `amzn.to`); eBay direto precisa do `campid` de 10 dígitos EPN (ou encurtador oficial `ebay.us`).

## 1. Streamlit Cloud

No Streamlit Cloud, abra **Manage app → Settings → Secrets**, adicione as entradas necessárias, salve e recarregue o app. A interface mostra apenas se a credencial está presente, nunca seu valor.

### Busca de tendências na web

Para habilitar a busca manual na aba **Sugestões**, crie uma chave no [painel oficial da Tavily](https://app.tavily.com/home) e adicione:

```toml
tavily_api_key = "SUA_CHAVE_TAVILY"
```

A chave é usada somente no clique em **Buscar tendências atuais na web** e nunca deve ser colocada na interface, no código, no CSV ou no GitHub. Cada marketplace selecionado gera uma consulta, sujeita aos limites/créditos e preços vigentes da Tavily. A busca retorna links e resumos de páginas web; não substitui relatórios oficiais de vendas nem conecta sua conta do marketplace. Consulte a [documentação da Search API](https://docs.tavily.com/documentation/api-reference/endpoint/search) e os [planos atuais](https://tavily.com/pricing).

### GitHub

```toml
github_token = "TOKEN_COM_ACESSO_AO_REPOSITORIO"
```

`github_token` dá acesso ao CSV do catálogo e permite salvar recibos de publicação. A interface mostra somente se a credencial está presente.

### Telegram

```toml
telegram_publisher_bot_token = "TOKEN_DO_BOT_TELEGRAM"
telegram_publisher_chat_id = "@SEU_CANAL_OU_ID_NUMERICO"
telegram_publish_enabled = false
```

Adicione o bot ao único canal/grupo autorizado e conceda permissão para publicar. Use o `@username` do canal/grupo ou um ID numérico negativo de grupo/canal; o app bloqueia IDs positivos de chats privados. `telegram_publish_enabled` é um opt-in manual separado e começa desativado. O bot envia uma mensagem por produto publicado, não faz mensagens diretas em massa nem broadcasting para listas. Nunca cole o token no chat, no CSV ou no código.

### Pinterest

```toml
pinterest_access_token = "TOKEN_OAUTH_DO_PINTEREST"
pinterest_board_id = "ID_NUMERICO_DO_BOARD"
pinterest_publish_enabled = false
```

O opt-in `pinterest_publish_enabled` começa desativado. A publicação cria um Pin público real; só ative após conferir credenciais e aprovar o produto revisado. A aprovação única confirma também o direito de uso da imagem. Um Pin exige título, link afiliado válido, imagem pública HTTPS e Board ID numérico. Preço estático Amazon é omitido.

### Dados Amazon e eBay

Cole apenas links de afiliado criados no portal do programa. O importador os preserva integralmente. Complete nome, categoria e imagem manualmente; os produtos começam inativos e sem aprovação. Existe somente a caixa **Aprovado para publicação**.

Para Amazon, não copie preço/imagem de páginas ou fontes raspadas. A exibição de preço/disponibilidade e o uso de conteúdo de catálogo requerem a fonte/API autorizada pelo programa e conformidade com sua licença. A Creators API documenta requisitos próprios de elegibilidade, cadastro e credenciais. Para eBay, não edite os parâmetros EPN: marque a aprovação única só depois de obter por escrito a autorização EPN aplicável ao conteúdo e ao canal. As aprovações antigas estão preservadas, sem efeito, em `data/archive/approval_flags_retired.csv`.

### Webhook opcional de rascunhos WhatsApp

Configure somente se você controla um endpoint HTTPS e deseja encaminhar um rascunho manualmente. Deixe a opção em `false` durante a preparação. O endpoint não deve enviar mensagens ao receber o payload: ele precisa tratar `action=create_draft` e `send=false` como uma solicitação para criar ou atualizar um rascunho.

```toml
whatsapp_draft_webhook_enabled = false
whatsapp_draft_webhook_url = "https://SEU-ENDPOINT-HTTPS/webhook/SEU-ID"
whatsapp_draft_webhook_secret = "CHAVE_ALEATORIA_DE_PELO_MENOS_32_CARACTERES"
whatsapp_draft_webhook_admin_pin = "PIN_ALEATORIO_PRIVADO_DE_PELO_MENOS_16_CARACTERES"
```

A URL não aceita query string, credenciais embutidas, redirecionamento, porta não padrão ou destinos locais. O app envia o texto e dados do produto aprovado, sem telefone ou lista de contatos, e assina o corpo com HMAC-SHA256. O endpoint deve validar `X-Axadinhos-Timestamp`, `X-Axadinhos-Signature` e `Idempotency-Key`; não há repetição automática. Use um PIN aleatório privado de pelo menos 16 caracteres, diferente da chave HMAC; ele é exigido no app público em campo mascarado. Uma resposta HTTP 2xx confirma apenas que o endpoint aceitou o handoff, não que uma mensagem foi enviada ou entregue. A ação está disponível somente como botão manual para produto ativo e aprovado, com PIN e confirmação explícita. Ela não é usada pelo GitHub Actions. Para eBay, o handoff só aparece após a única aprovação de publicação; aprove somente se já tiver obtido a autorização escrita EPN específica para mensageria.

Para validar a assinatura, calcule HMAC-SHA256 da concatenação `timestamp + "." + corpo HTTP bruto` usando a chave compartilhada e compare com o valor hexadecimal de `X-Axadinhos-Signature` depois do prefixo `sha256=`. Rejeite timestamps fora de uma janela curta (por exemplo, 5 minutos) e deduplique `Idempotency-Key`. O corpo inclui `event=axadinhos.whatsapp.draft.created`, `action=create_draft`, `send=false`, o produto e o texto do rascunho; não inclui destinatário. O receptor deve recusar qualquer payload diferente desse contrato e nunca transformar esse evento em comando de envio.

Este webhook não é o webhook de eventos da Meta e não se conecta à WhatsApp Cloud API. Um envio futuro exigirá integração oficial separada, número empresarial elegível, consentimento prévio por categoria, opt-out e respeito aos templates/janelas aplicáveis. Não conecte o endpoint a disparos para contatos sem opt-in. Consulte [requisitos de opt-in](https://developers.facebook.com/documentation/business-messaging/whatsapp/getting-opt-in), [webhooks oficiais da Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview) e [envio de mensagens pela Cloud API](https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages).

## 2. GitHub Actions

No repositório `Lucas10-GIT/axadinhos-vippe-bot`, abra **Settings → Secrets and variables → Actions**.

### Repository secrets

Configure apenas os segredos dos canais que pretende usar:

- `TELEGRAM_PUBLISHER_BOT_TOKEN`
- `TELEGRAM_PUBLISHER_CHAT_ID`
- `PINTEREST_ACCESS_TOKEN`
- `PINTEREST_BOARD_ID`

O workflow usa o `GITHUB_TOKEN` temporário do próprio run para gravar o estado no CSV, com permissão limitada ao job. Não crie um PAT adicional chamado `GITHUB_TOKEN`.

### Repository variables para cron

O cron verifica a fila a cada quatro horas, mas fica bloqueado por padrão. `AXADINHOS_AUTO_PUBLISH=true` é a trava geral. Além dela, ative somente o opt-in do canal desejado, com valor exato `true`:

- `AXADINHOS_TELEGRAM_AUTO_PUBLISH` — opt-in agendado do Telegram;
- `AXADINHOS_PINTEREST_AUTO_PUBLISH` — opt-in agendado do Pinterest.

Durante a configuração inicial, mantenha as três variáveis ausentes ou falsas. Um Secret configurado não liga o cron. O workflow processa no máximo uma oferta elegível por execução e aplica cooldown global. Revise todos os produtos **Ativos** e **Aprovados para publicação** antes de habilitar os opt-ins. WhatsApp, Instagram e TikTok não são alvos desse workflow.

Uma execução avulsa pelo formulário do Actions exige marcar `confirm_publish` e selecionar `publish_telegram`, `publish_pinterest` ou ambos. Ela pode criar conteúdo público real no(s) destino(s) selecionado(s).

## 3. Ordem segura de ativação

1. Configure `github_token` no Streamlit e confira apenas o indicador de presença.
2. Configure somente os Secrets dos canais que pretende usar. Mantenha `telegram_publish_enabled=false` e `pinterest_publish_enabled=false` enquanto revisa os dados.
3. Na aba **Produtos**, selecione o programa afiliado e importe poucos links já gerados no portal da Amazon, EPN, Shopee ou Mercado Livre. Para Amazon/EPN, confira `tag`/`campid`; para Shopee/Mercado Livre, confirme manualmente que o link curto ou roteado foi gerado na sua conta. Não altere a URL nem seus parâmetros.
4. Revise país, idioma, link afiliado, imagem e direitos de uso. Para eBay, obtenha a autorização escrita EPN aplicável ao conteúdo/canal antes de marcar **Aprovado para publicação**.
5. Salve os produtos; novos itens permanecem inativos e não aprovados. Prepare os formatos em **Anúncios** e verifique consentimento antes de compartilhar no WhatsApp.
6. Ative e aprove manualmente somente produtos revisados.
7. Ative o opt-in Streamlit do canal somente quando estiver pronto para uma publicação real. O botão da aba **Canais** mostra se o destino é Telegram, Pinterest ou ambos em sequência.
8. Configure Secrets e variáveis do Actions somente se desejar publicação agendada; mantenha a trava geral e cada opt-in por canal desativados por padrão.

## 4. Diagnóstico rápido

- **Link rejeitado:** confira HTTPS, domínio permitido e rastreamento (`tag` Amazon ou `campid` EPN de 10 dígitos). Para Shopee/Mercado Livre, confirme que o link veio do portal afiliado. Encurtadores reconhecidos: `amzn.to`, `ebay.us`, `shope.ee`, `s.shopee.com.br` e `meli.la`.
- **Rascunho Amazon sem preço:** comportamento esperado; o app não usa preço estático sem fonte/API licenciada.
- **Conteúdo ou Pin eBay bloqueado:** confira os dados e a aprovação única; para eBay, confirme antes a autorização escrita EPN aplicável ao conteúdo/canal.
- **Pin bloqueado:** confira nome, link afiliado, aprovação de publicação, URL pública HTTPS da imagem, direito de uso e Board ID.
- **Webhook WhatsApp desativado/incompleto:** confira `whatsapp_draft_webhook_enabled`, URL HTTPS, segredo HMAC e PIN administrativo nos Streamlit Secrets. O botão não envia mensagens e só aparece habilitado para produto ativo e aprovado.
- **Webhook aceitou, mas não há mensagem:** comportamento esperado; o endpoint recebe somente um rascunho (`send=false`). Qualquer envio real deve ser implementado à parte pela WhatsApp Business Platform com opt-in e opt-out.
- **Telegram indisponível:** confira `github_token`, `telegram_publish_enabled=true`, token, destino de canal/grupo e permissões do bot; o produto também precisa estar ativo, aprovado, elegível e fora do cooldown.
- **Pinterest indisponível:** confira `github_token`, `pinterest_publish_enabled=true`, token e Board ID; o produto também precisa estar ativo, aprovado, elegível e fora do cooldown.
- **Cron não publica:** confira a trava geral, o opt-in do canal, os Secrets, a aprovação do produto e o cooldown.
- **Falha ambígua ou estado `revisar`:** confira no Telegram e/ou Pinterest se a publicação ocorreu antes de alterar o estado; o sistema não tenta novamente automaticamente.
