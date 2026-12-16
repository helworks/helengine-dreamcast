# Harness Dreamcast do Demo Disc

A [prova Code](https://helworks.github.io/wiki.html#dc/codeRerun) de 16/12/2026 completa seis funções no Flycast. Os [ensaios de hardware](tuning/MEASUREMENTS.md) usam outro binário experimental. Consulte também o [resumo dos dez pares](tuning/measured.json) e os [limites de GD-ROM e VMU](tuning/media/README.md).

## Editar neste PC

Na raiz de helengine-dc, configure HELWORKS_SWEET_TEMP com a pasta absoluta fornecida e verificada pelo MCP Sweet Storage. Mantenha a sessão abaixo aberta para reutilizar o compilador, o contêiner KOS e o ambiente isolado de emulação.

~~~powershell
$env:TEMP=$env:TMP=$env:TMPDIR=$env:DOTNET_CLI_HOME=$env:HELWORKS_SWEET_TEMP
$it='tools/harness/iteration'
py -3.11 -B "$it/replay.py" --run dev-01 --stdin
~~~

Envie uma pasta com HarnessSceneComponent.cs e HarnessState.cs por linha, inclusive para reenviar uma edição após salvar. A, B, minus, position, gain-7 e double são exemplos embutidos. EOF encerra a sessão. Cada sessão precisa de um nome novo. Este PC já contém os insumos de [preparação](prepare/README.md), [compilação](iteration/README.md) e [runtime](runtime/README.md). Os resultados ficam em builds/helengine-dc/code-iteration-20261216.

O modo rápido recompila a unidade de gameplay a cada pedido usando Roslyn e o compilador do SH-4. Mantém cabeçalhos e oito instanciações de templates pré-compilados. Se uma alteração exigir novas instanciações, use o compilador com --quick descrito no guia de compilação. Mudanças de interface, assets ou motor exigem reconstrução dos insumos.

## Limites e comparação com boots independentes

O Flycast preserva um estado do menu no vblank 365 para cada um dos dois layouts revisados. Os hashes mascaram somente PresentCode e CodeGain. A troca exige que todo o resto do ELF seja idêntico e permite até 256 bytes em palavras de dois bytes. Cada restauração confere o hash do estado, os registradores e os bytes antes e depois da escrita. Os contadores nativos da sessão continuam avançando. O fim lógico fica no vblank 450 após mais 85 passos. Uma alteração maior ou em outro layout inicia o novo ELF do zero.

A prévia verifica o texto do HUD, os 28 registradores e a imagem do jogo. O controle inicia cada ELF distinto do zero, sem restauração nem escrita de RAM. Os dez executáveis das duas séries coincidiram com esses controles no ponto observado. Estados futuros e a RAM inteira ficam fora dessa comparação.

~~~powershell
py -3.11 -B "$it/replay.py" --run sprint-05 A B position minus gain-7 gain-9 gain-17 gain-31 gain-33 A B position minus double A
py -3.11 -B "$it/compare_cold.py" sprint-05 cold-05
py -3.11 -B "$it/compare_cold.py" sprint-05 cold-05 --offline
~~~

| Tempo local em segundos | [Série 03](iteration/sprint-03.json) | [Série 04](iteration/sprint-04.json) |
| --- | ---: | ---: |
| Preparação dos processos | 18,24 | 17,41 |
| Primeiro pedido | 4,63 | 8,29 |
| Mediana até o ELF, 14 pedidos seguintes | 0,88 | 1,51 |
| Mediana até o resultado, mesmos 14 pedidos | 1,55 | 2,81 |
| Mediana dos 12 pedidos com estado já criado | 1,51 | 2,65 |
| Primeiro uso do segundo layout | 4,12 | 7,93 |
| Novo boot de double | 5,49 | 7,01 |

Os valores incluem geração, compilação e entrega do ELF. O resultado inclui ainda navegação e leitura do jogo. O primeiro pedido fica fora das medianas. Na segunda série os processos iniciaram em paralelo. Houve variação de carga no PC, com 91% de CPU observados após a segunda medição. As séries não isolam o efeito da paralelização. Use cold-03 como controle offline tanto para sprint-03 quanto para sprint-04.

## Prova completa

A execução dc-code-20261216-r2 usa os ELFs de qualification, quatro boots independentes e as ferramentas MCP code_record, code_status e code_rerun. O alvo aceito é o ponto final da gravação. Quatro pedidos inválidos foram recusados sem alterar o estado observado. Os breakpoints do menu e da cena pararam nos vblanks 305 e 420. A única edição de C# troca CodeGain de 3 para 5. No vblank 450, a tela ainda exibe a atualização 14 com resultados 43 e 71, enquanto a RAM já contém 49 e 81 na atualização 16. Os pares A1/A2 e B1/B2 repetiram todos os quadros. A primeira diferença entre A e B aparece no quadro 423.

Consulte [coleta isolada](runtime/README.md) e [auditoria e publicação](proof/README.md). A gravação original contém 1.800 quadros internos sem áudio, 1.851 eventos e 43 verificações aprovadas. A validação cobre o Demo Disc em emulação.
