# PowerVR no Flycast

Aplique em uma cópia privada de Flycast `5aa091f` já preparada pelo EmuCap.
O instalador acrescenta `core/hw/pvr/helworks_trace.h` e instrumenta
`core/hw/pvr/ta.cpp`, `core/hw/pvr/Renderer_if.cpp` e `core/emulator.cpp`.
Uma segunda aplicação na mesma cópia é recusada.

```sh
trace=tools/harness/tuning/trace
python3 -B "$trace/apply.py" "$FLYCAST_COPY"
```

Depois de compilar, habilite o registro no processo Flycast com
`HELWORKS_DC_TRACE` apontando para um caminho Linux absoluto novo em pasta
privada. O arquivo JSONL contém dados brutos do jogo. A criação usa modo 0600
e recusa sobrescrita. Caminho inválido ou já usado produz aviso em stderr e
deixa o registro desativado. Sem a variável ou com valor vazio nada é gravado.
O limite é 256 MiB, com reserva para o último registro. Exceder o limite
ou falhar durante a escrita invalida a coleta. Gravar tem custo no host.

## Verificação offline

```sh
python3 -B "$trace/validate.py" "$HELWORKS_DC_TRACE"
FLYCAST_TEST_SOURCE="$FLYCAST_PREPARED" python3 -B "$trace/test_trace.py" -v
```

Os testes em WSL precisam de `HELWORKS_SWEET_TEMP` apontando para a reserva
privada já verificada e de g++ com C++17. O teste de aplicação lê só os três
arquivos da árvore preparada e modifica cópias temporárias.

Cada linha de `helworks-dc-pvr/1` contém `n` sequencial. O escritor usa um
mutex comum ao SH4 e ao renderizador. A ordem é a das observações. Atividade
assíncrona pode aparecer em intervalos diferentes entre execuções.

- `init` traz TA_OL_BASE, passe e continuação. `reset` marca soft reset.
  `ta` registra os 32 bytes aceitos em ordem little-endian e o estado e a lista
  do parser imediatamente antes do bloco. O ponto de observação é comum às
  gravações unitárias e em lote. `ignored` conta envios anteriores ao contexto
  e `overflow` indica que o buffer do TA estourou.
- `start_render` registra o pedido ao escalonador, o número de passes, a
  presença e a base do contexto e FB_W_SOF1. `queued` indica que QueueRender
  aceitou o trabalho. `render_done` vem do callback que sinaliza as
  interrupções Holly, com cycles e jitter fornecidos pelo escalonador.
- `process` observa o início do processamento pelo renderizador, incluindo
  endereço do contexto, dimensões e destino de textura. `render` e
  `framebuffer` indicam o retorno das respectivas funções. `present`
  registra apenas Present bem-sucedido. Esses eventos não comprovam o
  conteúdo dos pixels nem a conclusão física de trabalho na GPU.
- `vblank` registra o limite antes de emucap_service e descarrega o buffer
  em disco. O campo `ticks` de VBlank e dos dois callbacks de render do
  SH4 vem de sh4_sched_now64. O marcador `end` é escrito pelo destrutor
  no encerramento normal. Para uma gravação aberta terminada em VBlank,
  use `--partial`. O relatório indicará `closed=false`.

O validador confere a sequência, os contadores e as transições do parser
normal do Dreamcast, incluindo segundas metades de 64 bytes. Produz totais,
incrementos por VBlank, comandos por categoria, listas encerradas e o hash
dos blocos aceitos. A lista corrente começa em 7, sem tipo definido.
O hash `taSha256` cobre somente os bytes dos blocos em ordem. Guarde também
o hash do log para preservar os outros eventos. A análise pressupõe uma
partida contínua, sem restaurar silenciosamente o parser por save state.
