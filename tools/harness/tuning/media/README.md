# Mídia do Dreamcast

Aplique com `python3 -B apply.py PATH_FLYCAST` nesta pasta antes da compilação. O script verifica os quatro arquivos antes da escrita e permite reaplicação. Defina as variáveis antes de iniciar o processo. O perfil lê cada valor uma vez. Aceita inteiros decimais de 1 a 16 sem zeros à esquerda. O padrão é 1. Um valor inválido produz aviso e usa 1 nesse campo.

| Variável | Efeito |
| --- | --- |
| HELWORKS_DC_GD_READ | Divide a espera de DMA do GD-ROM nos caminhos de hardware e reios, inclusive com FastGDRomLoad. |
| HELWORKS_DC_GD_SEEK | Divide as duas esperas de 20 ms em SPI_CD_SEEK quando o Flycast usa STRICT_MODE. |
| HELWORKS_DC_VMU_READ | Divide o tempo de requisição e resposta de BlockRead de armazenamento do VMU. |
| HELWORKS_DC_VMU_WRITE | Faz o mesmo para BlockWrite. |
| HELWORKS_DC_GD_CAPACITY | Acima de 1, permite ampliar a área de alta densidade do GDI até 504150 setores vezes o fator. |

Os tempos positivos arredondam para cima em ciclos do agendador. Zero continua encerrando callbacks. No Maple os demais comandos do lote mantêm a contagem original, incluindo LCD e relógio. O limite de duração do lote continua valendo. As opções não aceleram o disco físico do host, PIO síncrono ou áudio. O GD-ROM permanece somente leitura. O VMU mantém os 128 KiB da imagem e seu formato de gravação.

No perfil ampliado, o lead-out acompanha o fim real da última faixa, com mínimo de 549300 FAD. A faixa 3 começa no LBA 45000 habitual. Cada arquivo deve caber em 2147483647 bytes por compatibilidade com fseek e conter setores completos após o offset. Divida imagens maiores em faixas GDI. O patch não cria setores nem altera os outros formatos. Acesso a setores altos depende também do software convidado.

Use `python3 -B test_apply.py PATH_FLYCAST` para verificar as substituições em memória. Compile `test_media.cpp` em C++17 com asserções habilitadas e execute o binário em uma pasta temporária reservada. Os avisos dos casos de entrada inválida são esperados. Estes testes verificam a transformação e a aritmética, sem medir desempenho ou compatibilidade em jogos.
