# Fontes de reuniões

O leitor consulta os eventos do calendário principal no intervalo informado. De cada evento, guarda o título, a data, o link e os participantes informados pelo Google. Um compromisso na agenda pode existir mesmo que a reunião tenha sido cancelada ou que nenhum participante tenha comparecido. Eventos marcados como cancelados são ignorados na coleta.

Quando um evento contém um documento Google identificado no título como transcrição ou notas do Gemini, o ASTRA exporta o texto pelo Drive e registra o vínculo com o evento. O título original permite distinguir uma transcrição de uma ata resumida.

A opção `--incluir-pasta-meet` busca também documentos Google criados no período em pastas chamadas Meet Recordings. O ID do Drive identifica o mesmo documento nas duas rotas de coleta. Quando há um evento associado, o diário preserva a data desse evento e sua referência.
