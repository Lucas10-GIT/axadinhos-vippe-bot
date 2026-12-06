# Axadinhos Vippe Bot

Aplicativo Streamlit para preparar ofertas de afiliados e publicar ofertas aprovadas no Telegram e no Pinterest. WhatsApp, Instagram e TikTok continuam com preparação manual; o webhook opcional do WhatsApp apenas encaminha rascunhos. O catálogo operacional fica em `data/products.csv` no GitHub.

## Programas afiliados aceitos

O importador aceita links já gerados no **Amazon Associados**, **eBay Partner Network (EPN)**, **Shopee Afiliados** e **Mercado Livre Afiliados**. Ele preserva a URL inteira, inclusive os parâmetros de atribuição, mas não cria links afiliados, não abre páginas de produto, não raspa HTML, não segue redirecionamentos e não chama APIs de afiliados. Links diretos da Amazon precisam ter `tag`; links `amzn.to` também são aceitos. Links diretos do eBay precisam incluir o `campid` EPN de 10 dígitos; `ebay.us` também é aceito. Para Shopee e Mercado Livre, os domínios HTTPS reconhecidos são `shopee.com.br`/`shope.ee` e `mercadolivre.com.br`/`meli.la`. Links curtos ou roteados devem ser copiados do portal de afiliados e confirmados manualmente; o app não verifica nem fabrica atribuição. Não cole links de produto comuns como se fossem links afiliados.

Links importados entram com dados vazios, inativos e não aprovados. Preencha título/categoria/imagem manualmente e confira a atribuição antes de salvar. Para Amazon, o gerador **não inclui preço estático** e bloqueia valores monetários explícitos em título/chamada: preço e disponibilidade devem ser consultados na página Amazon, a menos que no futuro exista API licenciada configurada. A plataforma não usa imagens de produto Amazon por scraping.

A planilha tem uma única aprovação ativa: **Aprovado para publicação**. Ao marcá-la, confirme os dados, o país/idioma, o link e sua atribuição, além do direito de uso da imagem para Pinterest. Para eBay, marque-a somente depois de obter a autorização EPN por escrito aplicável ao conteúdo e ao canal. Os campos de revisão/aprovação anteriores foram arquivados em `data/archive/approval_flags_retired.csv` e não bloqueiam o fluxo atual.

Na aba **Produtos**, o seletor **Programa afiliado / planilha** separa a visualização, edição e exportação. Ao escolher Amazon, eBay, Shopee ou Mercado Livre, a tabela e os downloads contêm apenas os produtos daquele programa. A opção **Todos os programas** mostra o catálogo completo. Salvar qualquer visão atualiza o único catálogo mestre (`data/products.csv`) sem apagar registros das demais plataformas. A importação em lote também é limitada à plataforma escolhida; links de outro programa são rejeitados naquela visão. CSV, Excel, TSV e JSON recebem nomes de arquivo específicos da plataforma.

## País de destino, idioma do anúncio e link afiliado

A aba **Mercados** separa três decisões: mercado de destino do produto/programa, idioma da peça e URL afiliada original. Alemanha (`DE` / `de-DE`) é o primeiro mercado; a configuração inicial também traz Brasil, Estados Unidos, Reino Unido, França, Itália e Espanha. Essa lista e os domínios reconhecidos são centralizados no dicionário `MARKETS` de `market_localization.py` para facilitar ajustes. Domínios diretos reconhecidos recebem inferência de país e idioma padrão; a inferência não segue redirecionamentos.

Antes de aprovar para publicação, confira a combinação país/idioma/programa/link. Uma URL direta de outro marketplace bloqueia a geração e publicação; essa validação técnica permanece mesmo com aprovação. Links curtos e roteados, como `amzn.to`, não informam o país e não são resolvidos automaticamente: confirme manualmente destino e atribuição e só então use a aprovação única de publicação. O app preserva o link submetido como destino do Pin e no texto do Telegram; não regenera parâmetros afiliados.

Os modelos de texto são localizados em português, alemão, inglês, francês, italiano e espanhol; o nome do produto continua exatamente como foi cadastrado, e chamadas personalizadas em português não são inseridas em peças de outro idioma. O preço de referência da tabela não é copiado para os rascunhos. Estes textos são prévias sujeitas a revisão: confira as divulgações comerciais e exigências legais e de cada plataforma no país-alvo antes de compartilhar.

Os quatro produtos Shopee que estavam arquivados foram restaurados no catálogo como rascunhos inativos e não aprovados. As caixas de aprovação antigas permanecem apenas no arquivo histórico; confira links e metadados e faça a aprovação única antes da publicação.

## Conteúdo copiável

A aba **Anúncios** monta rascunhos com disclosure próprio por programa e mantém o link original. WhatsApp leva o link no texto, com consentimento do destinatário; Instagram usa CTA para a bio e mostra a URL separada; TikTok mantém a URL separada e lembra a opção nativa de divulgação comercial. Para eBay, a aprovação única de publicação só deve ser marcada após obter a autorização EPN escrita aplicável; o handoff de mensageria permanece bloqueado até essa aprovação.

No Amazon Associados, a cópia usa a declaração exigida pelo contrato brasileiro: “Como participante do Programa de Associados da Amazon, sou remunerado pelas compras qualificadas efetuadas”. Para eBay, o texto identifica a relação de afiliado e a possível comissão. Confirme ainda as regras atuais da plataforma social e as exigências legais aplicáveis.

O webhook opcional de WhatsApp é apenas handoff manual de um rascunho aprovado para endpoint controlado pelo usuário. Vem desligado, não envia mensagens, não roda no cron, não recebe contatos e usa HMAC, chave de idempotência e `send=false`. Envio real exigiria integração oficial separada, opt-in/opt-out e demais políticas da Meta.

## Publicação no Telegram e Pinterest

Os dois destinos usam opt-ins independentes e começam desativados. O Telegram envia uma única mensagem de texto para o canal/grupo configurado pelo Bot API oficial; não envia mensagens diretas em massa nem faz broadcasting para listas. Configure um `@username` de canal/grupo ou um ID numérico negativo de grupo/canal, adicione o bot ao destino e conceda a permissão necessária. O texto mantém o link afiliado original, inclui disclosure localizado e não depende de imagem. Mensagens acima de 4096 caracteres são bloqueadas antes do envio.

O Pinterest usa a API oficial v5 e somente cria Pins linkados ao link afiliado original. Um Pin precisa de produto ativo e aprovado, título revisado, URL afiliada válida, imagem pública HTTPS e confirmação do direito de uso feita na aprovação única de publicação, além de Board ID e credenciais válidas. Para EPN, essa aprovação também representa a confirmação de que a autorização escrita aplicável foi obtida. Mantenha os Pins originais e relevantes e evite conteúdo repetitivo ou em grande volume.

O botão manual da aba **Canais** mostra o destino selecionado: Telegram, Pinterest ou ambos em sequência. Para o cross-post, o app valida todos os destinos antes do primeiro envio e salva o recibo de cada um antes de avançar. A publicação não é atômica; se um serviço falhar ou não confirmar o resultado, o produto vai para revisão e o sistema não tenta reenviar automaticamente.

O GitHub Actions processa no máximo uma oferta por execução. O cron a cada quatro horas exige a trava geral `AXADINHOS_AUTO_PUBLISH=true` e o opt-in do canal correspondente (`AXADINHOS_TELEGRAM_AUTO_PUBLISH=true` e/ou `AXADINHOS_PINTEREST_AUTO_PUBLISH=true`). Ambos ficam desativados por padrão. A execução manual pelo Actions também exige confirmação e seleção explícita de destino.

## Dados e painel

O painel reúne produtos, atividade registrada, comissão estimada e pendências. **Atenção agora** mostra dados incompletos, links sem rastreamento válido, produto inativo ou aguardando a aprovação única de publicação. Os status por canal indicam a entrega e não são aprovações adicionais. As visões rápidas do catálogo são somente leitura; os downloads CSV, Excel, TSV e JSON acompanham a plataforma selecionada e exibem somente a aprovação de publicação.

### Agente interno de manutenção

A aba **Agente** executa verificações determinísticas na renderização do app e aplica somente correções seguras conhecidas à cópia de trabalho desta sessão: inclui colunas essenciais ausentes com padrões conservadores, corrige IDs inválidos/duplicados e marca como `revisar` um estado `enviado` sem recibo para evitar reenvio. Uma falha temporária na leitura do GitHub mantém o rascunho da sessão quando disponível e informa que a atualização não foi carregada. O catálogo só é gravado no GitHub quando o usuário usa **Salvar produtos**.

O agente não edita código em produção, não exibe valores de Secrets, não altera links, não ativa ou aprova produtos e não publica ofertas. Nomes/links ausentes e defeitos fora das regras conhecidas exigem revisão manual. Portanto, a ferramenta ajuda a recuperar problemas previstos, mas não pode prometer corrigir qualquer defeito automaticamente.

## Sugestões de produtos em alta

A aba **Sugestões** é separada do catálogo operacional e mostra até 10 oportunidades do mês para TikTok Shop, Shopee e Amazon. Ela cruza um arquivo de sinais de tendência com um relatório mensal de afiliados opcional. Filtre por marketplace ou trecho do produto/categoria e priorize o top 10 pela oportunidade combinada, pela tendência ou pelos seus resultados próprios quando houver correspondências com pelo menos 10 cliques. Baixe os modelos vazios na própria página; não há produtos, métricas ou previsões de exemplo pré-carregados.

O arquivo de tendências requer `mes` (`AAAA-MM`), `plataforma`, `produto` e `vendas_30d`. Categoria, preço em reais, crescimento percentual, ofertas concorrentes, fonte e URL da fonte são opcionais. O relatório de afiliados usa `mes`, `plataforma`, `produto`, `cliques`, `pedidos` e `comissao_brl`. O cruzamento exige mês e plataforma iguais, além do nome do produto após normalização de maiúsculas e acentos; não é feito pareamento aproximado. Evite carregar mais de uma exportação acumulada para o mesmo produto e mês.

O índice de tendência usa percentis por plataforma para vendas (60%), crescimento (25%) e menor concorrência (15%), renormalizando os pesos quando faltam sinais opcionais. O índice dos seus dados usa conversão (70%) e comissão por clique (30%). Com ao menos 10 cliques correspondentes, o índice comparativo combina tendência (70%) e dados próprios (30%); com menos dados, ordena apenas pela tendência. Dez cliques é uma regra operacional de cautela, não uma garantia estatística. O índice não é taxa de conversão nem previsão de vendas. Dados importados são usados somente na sessão do Streamlit e não são salvos no catálogo do GitHub.

A aba também tem **Buscar tendências atuais na web**, uma ação manual que usa a API Tavily Search para pesquisar páginas recentes relacionadas a TikTok Shop, Shopee e Amazon. Configure `tavily_api_key` nos Streamlit Secrets; cada marketplace selecionado dispara uma consulta e pode consumir créditos conforme o plano do provedor. A interface mostra somente os títulos encontrados, como nomes candidatos de produtos, sem resumos, trechos, datas ou links, e remove nomes repetidos. Use **Filtrar nomes de produtos encontrados** para localizar correspondências parciais; o filtro ignora maiúsculas e acentos, atua somente nos resultados da sessão e não faz novas consultas. Esses títulos não são uma classificação oficial nem confirmam vendas ou correspondem necessariamente a nomes exatos de produtos. Os dados da web ficam apenas na sessão e não são adicionados ao ranking mensal, ao catálogo ou à fila de publicação.

O app não conecta às contas dos portais nem consulta tendências em segundo plano. Carregue apenas relatórios e dados que você esteja autorizado a usar. A ferramenta oficial Oportunidades de Produtos do TikTok Shop pode servir como referência para contas elegíveis; o próprio SoldTrack proíbe extração automatizada/em massa em seus termos. As sugestões não são aprovadas automaticamente nem entram na fila de publicação.

## APIs e credenciais

Não há segredo Amazon ou eBay necessário para importar links prontos. A API não está integrada. A Creators API da Amazon exige participação no programa do marketplace-alvo, cadastro para acesso e credenciais; a documentação atualmente lista requisito de 10 vendas qualificadas nos últimos 30 dias. A Browse API do eBay requer token de aplicação e não substitui a geração de URLs EPN rastreadas. Não tente contornar aprovação por scraping.

Veja [CONFIGURAR-SECRETS.md](CONFIGURAR-SECRETS.md) para os nomes dos Secrets e opt-ins. Streamlit Cloud e GitHub Actions têm armazenamentos de Secrets separados. Tokens não devem ser colados no chat, CSV, código ou commits.

## Testes locais

Os testes usam sessões falsas; não fazem chamadas reais aos programas de afiliados, GitHub, Telegram, Pinterest ou webhook. Eles cobrem importação de relatórios e ranking mensal, preservação de link, validação de tags/campaign ID, disclosures, pré-validação, gates de aprovação, envio sequencial e falhas parciais.

```bash
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

## Fontes oficiais

- [TikTok Shop — como encontrar produtos mais vendidos e oportunidades](https://seller.tiktok.com/br/blog/como-encontrar-os-produtos-mais-vendidos-no-tiktok-shop-brasil-um-guia-para-vendedores/10026318/?lang=pt-BR)
- [Shopee — como gerar links de afiliado ou ID de produto](https://help.shopee.com.br/portal/10/article/128461-Como-gerar-seus-links-de-Afiliado-ou-ID-de-produto-para-compartilhar)
- [Shopee — programa de afiliados](https://shopee.com.br/m/afiliados)
- [Mercado Livre — Afiliados e Criadores](https://www.mercadolivre.com.br/l/afiliados-home)
- [Mercado Livre — termos de uso do programa](https://www.mercadolivre.com.br/ajuda/30228)
- [Telegram Bot API — sendMessage](https://core.telegram.org/bots/api#sendmessage)
- [Amazon Associates Brasil — Contrato Operacional](https://associados.amazon.com.br/help/operating/agreement/)
- [Amazon Associates Brasil — Políticas do Programa](https://associados.amazon.com.br/help/operating/policies/)
- [Amazon Creators API — introdução e requisitos](https://affiliate-program.amazon.com/creatorsapi/docs/en-us/introduction)
- [eBay Partner Network — Network Agreement](https://partnernetwork.ebay.com/page/network-agreement)
- [eBay EPN — criar link afiliado](https://partnernetwork.ebay.com/resources/create-your-affiliate-link)
- [eBay — estrutura de link rastreado](https://developer.ebay.com/api-docs/buy/static/ref-epn-link.html)
