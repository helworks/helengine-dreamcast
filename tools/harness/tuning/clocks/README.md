# SH4 e PowerVR no Flycast da harness

Use uma cópia independente do Flycast `5aa091fde632fb332c8d8c34e280d62dc951954c`
já preparada pelo EmuCap, com os patches 0001 a 0003 e os hooks do interpretador.
Antes da compilação execute nesta pasta

```sh
python3 -B apply.py "$FLYCAST"
```

O aplicador confere todas as âncoras antes de escrever e recusa reaplicação.
Reserve um processo novo por perfil e mantenha `Dynarec.Enabled=no`.

| Variável | Escala sobre o perfil em uso |
| --- | --- |
| `HELWORKS_DC_SH4` | custo por instrução no interpretador |
| `HELWORKS_DC_PVR` | espera emulada até a conclusão do render |

Cada variável aceita percentuais decimais inteiros de 100 a 8000 sem sinal,
espaços ou zeros à esquerda. O padrão é 100. A ausência de ambas desliga a
telemetria. Um valor inválido desativa os dois ajustes e emite `invalid`.
Descarte esse processo. Use 100 explícito em ambos como controle e altere
uma variável por vez antes de combinar os ajustes.

## Interpretação

O parâmetro nativo `Sh4Clock` afeta a tradução de blocos em
`core/hw/sh4/dyna/decoder.cpp`. A harness executa o interpretador e debita o
retorno de `Sh4Cycles::countCycles` em `executeCycles`. O ajuste incide nesse
débito, inclusive nos custos de memória calculados dentro de `countCycles`.
O interpretador já aplica `CPU_RATIO` igual a 8 no modo normal e 1 com
`STRICT_MODE`. Assim, 800% compensa o fator 8 do modo normal nesse débito.
O percentual é relativo ao build de controle. Ele não mede MHz ou FPS.

Para cada custo positivo C, o débito inteiro é a divisão de `100*C + resto`
pelo percentual SH4. A instrução seguinte herda o resto da divisão.
Isso permite débitos fracionários acumulados mesmo a 8000%. Um reset do
interpretador zera o resto. Os débitos separados de cache, acessos externos
e exceções seguem o código original. O escalonador mantém as fatias de 448
ciclos, incluindo as atualizações de vídeo e periféricos.

Em `core/hw/pvr/spg.cpp`, `scheduleRenderDone` usa 4096 ciclos sem contexto
e, no Dreamcast com contexto, o menor valor entre 1500000 e
`450000 + 100*size`, onde size é o total de dados TA calculado pelo core.
O novo prazo de `render_end_schid` é `ceil(ciclos*100/PVR)`. O callback
`rend_end_render` continua levantando as três interrupções e aguardando a
thread de renderização quando necessário. A precisão de entrega depende da
fatia do escalonador. VBlank, rasterização no host e limites do TA permanecem
inalterados.

## Evidência e continuidade

Cada linha de stderr iniciada por `HELWORKS_DC_CLOCKS ` contém JSON com
`phase`, `sh4`, `pvr`, `cpu` e `render`. Os dois vetores são cumulativos
por processo e registram chamadas de custo positivo, soma original e soma
ajustada. As fases são `config` ou `invalid` na leitura do ambiente e
`cpu` ou `render` nas potências de dois de cada contador, a partir de um.
Use a amostra mais recente sem somar linhas. O ajuste só tem efeito observado
se a soma ajustada do domínio for menor. Uma amostra parcial mede o débito
ou o agendamento e não comprova entrega da interrupção ou desempenho final.

O checkpoint gerenciado mantém os 24 bytes do cabeçalho EmuCap. A 100/100
os campos ficam idênticos aos originais. Nos demais perfis os 16 bits altos
dos campos unit e memory_ops guardam SH4 e PVR, respectivamente. Os bits
3 a 15 de memory_ops guardam o resto. A leitura recusa perfis diferentes
e restos fora da faixa antes da substituição do estado. O core já serializa
`render_end_schid` em `sh4_sched.cpp`. Os contadores de diagnóstico continuam
por processo. Estados brutos sem esse cabeçalho ficam fora deste contrato.

## Teste offline

Com TMPDIR apontando para sua reserva privada e FLYCAST para a cópia
transformada acima, execute nesta pasta

```sh
g++ -std=c++17 -Wall -Wextra -Werror -pedantic -fsanitize=undefined -O2 \
  -I"$FLYCAST/core" test_clocks.cpp -o "$TMPDIR/test_clocks"
"$TMPDIR/test_clocks"
```

O teste sintético usa o leitor de cabeçalho real, valida perfis incompatíveis
e continuidade da fração e cobre 63.208 combinações por domínio. A validação
do ensaio completo depende de execução separada no Flycast instrumentado.
