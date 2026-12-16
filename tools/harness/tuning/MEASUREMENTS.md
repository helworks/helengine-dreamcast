# Dreamcast · ensaios locais do Demo Disc de 16/12/2026

A revisão offline aceitou dez pares de partidas frias, cada uma com geração
própria. São experimentos privados de hardware emulado, fora do ranking.
As versões de Flycast, replay e sonda são fixadas por SHA-256 em
`trial.py`. O runtime verifica o MCP e os arquivos de suporte antes de
copiar o Flycast modificado para o tmpfs descartável de cada partida.

## Replay sem entrada

O controle usa o interpretador da harness a 100%. A coluna de CPU indica
o multiplicador relativo aplicado ao custo de emissão do SH4. O PowerVR
escala o atraso de conclusão do render. Os detalhes estão em
[clocks/README.md](clocks/README.md).

| Pastas 01 e 02 | Perfil CLI | SH4 % | PVR % | MiB | Blocos TA | Eventos render_done até F360 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Stock | stock | 100 | 100 | 16 | 46.530 | 75 |
| Cpu | cpu | 800 | 100 | 16 | 206.040 | 329 |
| Pvr | pvr | 100 | 800 | 16 | 46.530 | 75 |
| Ram | ram | 100 | 100 | 256 | 46.530 | 75 |
| Combined | combined | 800 | 800 | 256 | 206.666 | 330 |
| MaxCpu | maxcpu | 8000 | 100 | 16 | 217.934 | 348 |
| MaxPvr | maxpvr | 100 | 8000 | 16 | 46.530 | 75 |
| MaxBoth | maxboth | 8000 | 8000 | 256 | 218.560 | 349 |

SH4 a 8000% chegou ao VBlank 360 nas quatro partidas em que foi usado.
Os callbacks do replay exibiram os seguintes prazos e atrasos de entrega
em ciclos do escalonador.

| PVR % | Prazo solicitado | Jitter observado |
| ---: | ---: | ---: |
| 100 | 1.500.000 | 352 |
| 800 | 187.500 | 212 |
| 8000 | 18.750 | 66 |

A redução do prazo por si só conservou a contagem de 75 conclusões no
replay a SH4 100%. As contagens são de eventos emulados. A execução usa
modo ilimitado e não mede FPS do host. A presença de RAM extra no replay
só confirma a ativação do adaptador.

## Sonda de RAM na cena Code

Os pares Probe16A/B e Probe256A/B usam o ELF instrumentado descrito em
[ram/README.md](ram/README.md), respectivamente com `stock --probe` e
`ram --probe`. A rota fica neutra até F335, pressiona A em F336–350 e
F366–380 e retorna ao neutro nos intervalos e até F450. Em F450 o MCP
lê 64 bytes no deslocamento 2531680 da RAM nativa. O revisor reproduz
a codificação little-endian e confere os 16 campos, o recibo de memória
e os eventos de seleção de banco do host.

O controle indicou 16 MiB e zero bancos adicionais. Com 256 MiB, o jogo
leu as 120 palavras de teste nos 15 bancos de 16 MiB sem erros, com
máscaras de leitura e escrita 65534. A prova cobre oito posições por
banco. O alocador normal continua com 16 MiB. A janela adicional é
explícita e a prova não valida DMA ou uso de cada byte disponível.

## Reprodução e revisão

Execute a partir de `helengine-dc` em WSL Ubuntu-24.04, com
`HELWORKS_SWEET_TEMP` apontando para sua reserva própria ativa e
verificada no Sweet Storage. Nunca reutilize uma pasta de resultados.
O launcher cria Xvfb privado, som dummy e namespace de rede isolado.
Os exemplos abaixo usam nomes novos.

```sh
bash tools/harness/runtime/run.sh -- tools/harness/tuning/trial.py Example01 maxcpu
bash tools/harness/runtime/run.sh -- tools/harness/tuning/trial.py Example02 ram --probe
```

Para reconstruir a matriz em uma raiz nova, use os prefixos da tabela com
01 e 02, mais Probe16 e Probe256 com A e B. Os resultados privados ficam em
`../builds/helengine-dc/tuning-20261216/measurements`. Para revisar a matriz
existente sem executar o emulador

```sh
python3 -B tools/harness/tuning/test_review.py
python3 -B tools/harness/tuning/review.py ../builds/helengine-dc/tuning-20261216/measurements
```

O revisor aceita `--groups Stock MaxCpu` para um subconjunto e `--save`
para criar uma única vez o resumo completo em `review.json`. Cada partida
conserva os recibos de lançamento, entrada, avanço, leitura e parada, o log
do host, o trace TA e hashes dos pixels 640×480. A observação de pixels foi
repetida durante cada pausa. Apenas hashes foram preservados, portanto
a revisão offline compara os registros e não pode recalcular os pixels.

Todos os traces terminaram exatamente em VBlank, sem evento end porque
o MCP encerrou os processos. A validação parcial exige a última fronteira,
sequência, ausência de perdas e parâmetros completos. As repetições
coincidiram nos hashes RGB, nas leituras, nas amostras cumulativas e na
sequência de eventos do jogo. O digest dessa sequência exclui o número
global e as mensagens assíncronas process, render, framebuffer e present.
O SHA-256 dos arquivos originais é preservado por execução. Os logs e
dados TA contêm material bruto do jogo e devem permanecer privados.
