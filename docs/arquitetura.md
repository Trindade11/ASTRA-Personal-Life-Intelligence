# Estrutura do ASTRA

O diário conserva a história. O grafo permite perguntar quais oportunidades mobilizam as mesmas pessoas, quais relatos sustentam uma hipótese e quais resultados confirmam ou enfraquecem uma previsão. O primeiro domínio reúne carreira, empresa e estabilidade financeira pessoal. As finanças pessoais e empresariais podem aparecer em relatos distintos, cada um com sua própria origem.

## Os quatro motores da conversa

| Motor | Responsabilidade | Primeira versão |
| --- | --- | --- |
| Life Context Engine | Anamnese, história, pessoas, projetos, produtos, objetivos e fontes | Diário SQLite, importador JSON e leitores Google |
| Life Cycle Engine | Mapa natal, efemérides, ciclos e interpretação simbólica | Registro manual de ciclos com fonte e data. Cálculo astronômico automatizado é uma etapa futura |
| Life Intelligence Engine | Relacionar registros, testar hipóteses e reconhecer o desfecho real | Fontes citadas por ID, revisão de previsões e contagem semanal por projeto |
| Life Guidance Engine | Oferecer um cenário em linguagem cotidiana | Panorama Markdown com perguntas e referências. Orientações escritas podem ser importadas com suas fontes |

O primeiro panorama é determinístico. A incorporação de um modelo de linguagem poderá aproveitar o mesmo contrato e produzir rascunhos de mensagens ou publicações que o usuário revise. A coleta e o panorama já funcionam de forma independente.

## Seis áreas do conhecimento

| Área | Informação a preservar | Como começar |
| --- | --- | --- |
| 01 · Mapa natal | Local, coordenadas, data, hora civil, fonte da hora, fuso histórico, método de casas | Registrar os dados de nascimento em anamnese privada e verificar a base antes de incorporar um cálculo |
| 02 · Efemérides | Instante UTC, posições, método de cálculo, versão e fonte | Anotar uma referência reprodutível em `origem` ao importar um ciclo. A proposta de cálculo futuro usa Swiss Ephemeris |
| 03 · Diário | Acontecimento, conversa, decisão, emoção, resultado | Texto livre por dia, com citação de e-mail, evento ou transcrição quando houver |
| 04 · Interpretações | Leitura do período, previsão original e sua avaliação posterior | Criar registros distintos. A avaliação cita tanto a previsão quanto o ocorrido |
| 05 · Ciclos de longo prazo | Horizonte de três anos, transições, revisões por mês e objetivos | Anamnese com o horizonte e registros de ciclo ligados ao mesmo objetivo |
| 06 · Orientação | O que merece atenção, opções de posicionamento e pergunta aberta | Panorama semanal com IDs e orientações em linguagem cotidiana |

Ao incorporar astrologia, documente a fonte da efeméride, o fuso da data de nascimento e o método usado. Uma posição calculada sustenta uma leitura simbólica. Evidências comerciais, como uma proposta assinada ou um pagamento recebido, têm outra origem. As datas e posições mencionadas no chat inicial aguardam verificação independente. O sistema já aceita interpretações como `ciclo`, com texto voltado à experiência concreta, e hipóteses datadas para revisão posterior.

### Validação do cálculo do mapa natal

Para reproduzir um mapa do projeto de origem, o primeiro caso de comparação deve registrar estes elementos:

| Etapa | O que registrar e conferir |
| --- | --- |
| Hora de nascimento | Data e hora civil originais, precisão informada, identificador de fuso IANA e conversão para UTC segundo as regras históricas locais. Uma hora ambígua ou inexistente exige esclarecimento |
| Local de nascimento | Latitude, longitude, convenção de sinal e fonte das coordenadas. Diferenças de posição afetam sobretudo o ascendente e as cúspides |
| Efemérides | Biblioteca e versão, arquivos utilizados e respectivos hashes, escala de tempo esperada pela função, referencial geocêntrico ou topocêntrico e zodíaco adotado. Registrar o método efetivamente usado pela biblioteca |
| Casas e ângulos | Sistema de casas e convenções para ascendente, meio do céu e cúspides. Preservar eventuais erros ou limitações do método para a latitude utilizada |
| Conferência independente | Comparar as longitudes planetárias, o ascendente e as cúspides com uma referência de configuração idêntica. Usar diferenças angulares circulares, inclusive na passagem de 359° para 0°. Documentar as tolerâncias a partir da precisão da entrada e da referência |

A importação de uma pasta de efemérides começa pelo inventário dos arquivos, datas cobertas e documentação de cálculo. Ter os arquivos de posições planetárias resolve apenas uma parte da reprodução de um mapa: horário, coordenadas e convenções também precisam ser conhecidos. Esse é o roteiro de validação do ASTRA. A aplicação atual recebe as interpretações registradas manualmente.

## Contrato dos registros

Cada registro tem `id` estável, `tipo`, `data` civil ISO, `titulo`, `texto` e `origem`. Os campos opcionais `entidades` e `fontes` são listas. `entidades` aceita objetos com `tipo` e `nome`. Os tipos disponíveis são pessoa, organizacao, projeto, produto, oportunidade, objetivo e tema. A origem guarda a referência externa ou a identificação do relato. `fontes` contém os IDs locais usados como evidência. O armazenamento adiciona os instantes de criação e atualização em UTC.

| Tipo | O que pode sustentar |
| --- | --- |
| email, reuniao, transcricao | Existência e conteúdo de uma mensagem, agendamento ou documento |
| anamnese, diario, resultado | Contexto, experiência ou resultado relatado pelo usuário |
| ciclo | Interpretação simbólica registrada |
| hipotese, previsao | Ideia a investigar ou expectativa datada |
| avaliacao | Revisão que liga previsão e acontecimento |
| orientacao | Recomendação com fontes explícitas |

O SQLite mantém o texto completo e valida referências na transação. O Neo4j recebe dois rótulos, `AstraRegistro` e `AstraEntidade`, e as relações `CITA` e `TRATA_DE`. O comando `grafo` atualiza a projeção do diário inteiro, adequada ao piloto de 30 dias. A identidade estável e as restrições de unicidade permitem repetir a operação. Uma leitura posterior da mesma fonte externa pode atualizar seu conteúdo. Para revisar um relato ou uma previsão, crie um novo ID e cite o anterior. O instante de criação permite distinguir uma previsão registrada a tempo de outra inserida retrospectivamente.

Um exemplo de caminho navegável é `avaliação → CITA → resultado → TRATA_DE → oportunidade`. Uma entidade identificada em uma reunião pode ser registrada manualmente em um relato que cita a transcrição. Essa operação preserva a diferença entre a fala original e a interpretação feita depois.
