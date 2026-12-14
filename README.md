# ASTRA — Personal Life Intelligence

Um diário pessoal para responder, a cada semana, “considerando o que vivi e o que quero construir, o que merece minha atenção agora?”. O primeiro experimento acompanha carreira e estabilidade financeira durante 30 dias. Uma conversa comercial pode gerar três registros diferentes ao longo do tempo, como o convite no calendário, o compromisso que ficou na transcrição e o resultado que você confirmou depois.

## Abrir o painel no navegador

Na pasta do projeto, execute `python -m astra painel` e abra [http://127.0.0.1:3000](http://127.0.0.1:3000). No Windows, você também pode usar `py -m astra painel`. O painel mostra o panorama semanal, o texto de cada registro e suas fontes. Escolha uma data para consultar a semana correspondente.

O painel lê o diário SQLite da pasta `dados/` (ou de `ASTRA_HOME`) e funciona com a biblioteca padrão do Python. Um clone novo começa com o diário vazio. Para experimentar com o exemplo abaixo, execute `ASTRA_HOME=dados/demo python -m astra painel` após a importação e selecione a semana de 14/12/2026.

## Experimentar em dois minutos

Na raiz do projeto, com Python 3.11 ou mais recente, rode o exemplo fictício em um diário separado.

```sh
ASTRA_HOME=dados/demo python -m astra importar exemplos/semana.json
ASTRA_HOME=dados/demo python -m astra semana --inicio 2026-12-14
ASTRA_HOME=dados/demo python -m astra ver demo:notas
```

O panorama cita IDs consultáveis. Rodar a importação outra vez mantém os mesmos seis registros. Os comandos locais usam a biblioteca padrão do Python e SQLite.

## Começar seu diário

1. Rode `python -m astra iniciar`. A pasta privada padrão é `dados/`. Você pode escolher outra com `ASTRA_HOME`.
2. Copie `modelos/anamnese.json` para `dados/anamnese.json`. Preencha o texto e a data, depois rode `python -m astra importar dados/anamnese.json`.
3. Registre o dia em linguagem livre e consulte a semana. Em um terminal interativo, o comando do diário aceita várias linhas.
4. Abra os registros citados por ID com `python -m astra ver ID`. Use o roteiro de 30 dias para preservar a previsão, registrar o desfecho e escrever sua revisão.

```sh
python -m astra diario --data 2026-12-16 --titulo "Conversa sobre o piloto" --projeto "Projeto Farol"
python -m astra semana --inicio 2026-12-14
```

Para acompanhar apenas os e-mails que você escolher, salve um ou mais filtros pessoais.
`tema` procura uma expressão no assunto ou no corpo. `assunto` procura um trecho do assunto. `titulo` compara o assunto completo. Uma mensagem pode atender a qualquer filtro marcado.

```sh
python -m astra filtros marcar tema "renovação de contrato"
python -m astra filtros marcar assunto "relatório semanal"
python -m astra filtros marcar titulo "Boletim de oportunidades"
python -m astra filtros listar
```

Com autorização da sua conta Google, o ASTRA lê mensagens do Gmail, eventos do calendário principal e documentos de transcrição ou anotações associados a esses eventos. O Neo4j recebe o índice do diário mediante um comando explícito. Para as integrações, use um ambiente virtual e instale `requirements.txt`.

- [Como conectar Gmail, Calendar, Drive e Neo4j](docs/conexoes.md)
- [Arquitetura, modelo do grafo e papel dos ciclos](docs/arquitetura.md)
- [Roteiro pessoal do experimento de 30 dias](modelos/primeiro-ciclo.md)
- [Como eventos e documentos de reunião se relacionam](docs/fontes-de-reunioes.md)

Para executar os testes de regressão, rode `python -m unittest discover -s tests -v`. O repositório contém código, modelos e exemplos fictícios. Arquivos do diário, credenciais e tokens locais ficam em `dados/`, ignorada pelo Git.
