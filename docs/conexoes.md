# Conexões pessoais do ASTRA

## Preparar o ambiente

Em Linux ou macOS, na pasta do projeto, execute os comandos abaixo. No Windows, a ativação do ambiente virtual fica em `.venv\Scripts\activate`.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m astra iniciar
```

## Gmail e reuniões do Google

Crie um cliente OAuth do tipo **Desktop app** em um projeto pessoal no Google Cloud. Habilite Gmail API, Google Calendar API e Google Drive API. Configure a tela de consentimento e, se o app estiver em teste, inclua sua conta entre os usuários de teste. Guarde o JSON de cliente como `dados/google-client.json` ou indique o caminho em `GOOGLE_CLIENT_FILE`. O consentimento abre no navegador do computador que executa a coleta e retorna por loopback.

```sh
python -m astra filtros marcar tema "renovação de contrato"
python -m astra filtros marcar assunto "relatório semanal"
python -m astra coletar email --de 2026-12-14 --ate 2026-12-20
python -m astra coletar reunioes --de 2026-12-14 --ate 2026-12-20
python -m astra semana --inicio 2026-12-14
```

Um filtro do tipo `tema` encontra a sequência de palavras no assunto ou no corpo. O tipo `assunto` procura a sequência no assunto e cobre títulos que variam por data ou edição. Para acompanhar um título fixo, use `python -m astra filtros marcar titulo "Boletim de oportunidades"`. A comparação do título completo ignora maiúsculas, minúsculas e espaços extras. O filtro de tema usa palavras e expressões que você definiu.

O ASTRA envia os filtros marcados na busca ao Gmail e confere as correspondências antes de gravar. Basta atender a um deles. O panorama também aplica a seleção ao acervo existente. Use `python -m astra filtros listar` para ver os IDs, `python -m astra filtros desmarcar 1` para desativar uma regra e `marcar` com o mesmo texto para reativá-la. Desmarcar todas pausa a coleta e oculta os e-mails do panorama. O histórico continua consultável por ID.

Você pode refinar a busca daquela execução com `--consulta 'from:contato@example.org'`. Em um diário sem preferências cadastradas, uma consulta explícita permite a coleta avulsa. As datas são inclusivas no fuso `America/Sao_Paulo`, configurável com `--fuso`. Cada coleta percorre todas as páginas do intervalo e grava em uma transação. Em caso de falha, corrija a conexão e repita o mesmo comando.

O Gmail usa `gmail.readonly`. O leitor recupera assunto, participantes e corpo textual, com preferência pela parte texto e alternativa HTML. O calendário usa `calendar.events.readonly` e inclui os compromissos que começam no período. Para os documentos anexados identificados no título como transcrição ou Gemini, o Drive usa `drive.readonly` e exporta o texto. Um convite sozinho comprova o agendamento. Um documento do Gemini pode ser uma ata resumida. O título e o link permitem verificar a fonte.

Os tokens das duas coletas são independentes. Selecione sua conta pessoal no consentimento. A coleta é manual e incremental por ID no intervalo informado. Para resgatar documentos avulsos, acrescente `--incluir-pasta-meet` à coleta de reuniões. Ela inclui todos os Google Docs criados no intervalo dentro das pastas chamadas Meet Recordings às quais sua conta tem acesso. Um documento avulso usa a data de criação. Quando há um evento vinculado, a data é a do evento. O ID do Drive evita duplicação pelas duas rotas. A exclusão de um item na origem não apaga o registro local. Para revogar acesso, use as conexões de terceiros na conta Google. O banco SQLite e os tokens ficam no disco local e devem receber a mesma proteção que seus e-mails.

## Neo4j AuraDB Free

Com uma instância dedicada já criada no Aura, guarde o arquivo de credenciais fornecido pelo console em `dados/aura.txt` (ou em `ASTRA_HOME/aura.txt`). Execute `python -m astra grafo`. O ASTRA usa a Query API HTTPS do próprio endereço Aura para criar as restrições e gravar nós e relações em uma projeção transacional.

Também é possível configurar `NEO4J_URI`, `NEO4J_USERNAME` e `NEO4J_PASSWORD` no ambiente. `NEO4J_DATABASE` usa `neo4j` por padrão. As variáveis têm precedência sobre o arquivo e devem formar uma configuração completa. Para o Neo4j Community local, o comando usa o driver Bolt.

[Console Neo4j Aura](https://console.neo4j.io/)

## Instância local gratuita com Neo4j Community

Com Docker Compose disponível, estes comandos criam uma instância dedicada com volume persistente. O Bolt escuta apenas em `127.0.0.1:17687`. O script gera uma senha local na primeira execução. O exemplo abaixo carrega o arquivo gerado pelo próprio script.

```sh
python scripts/configurar_neo4j_local.py
docker compose --env-file dados/neo4j.env up -d
set -a
. ./dados/neo4j.env
set +a
python -m astra grafo
```

Na primeira inicialização, aguarde o Neo4j registrar `Started.` em `docker compose --env-file dados/neo4j.env logs neo4j`. Para pausar a instância e manter o volume, use `docker compose --env-file dados/neo4j.env stop`.

## Conferir no grafo

O índice contém títulos, datas, origem, participantes e entidades associadas. O corpo integral das mensagens e das transcrições permanece no SQLite. Estas consultas mostram um caminho até a fonte e os temas recorrentes em um período.

```cypher
MATCH (a:AstraRegistro {tipo: 'avaliacao'})-[:CITA]->(s:AstraRegistro)
RETURN a.titulo, s.tipo, s.titulo, s.origem;

MATCH (r:AstraRegistro)-[:TRATA_DE]->(e:AstraEntidade)
WHERE r.data >= date('2026-12-14') AND r.data < date('2026-12-21')
RETURN e.tipo, e.nome, count(DISTINCT r) AS registros
ORDER BY registros DESC;
```
