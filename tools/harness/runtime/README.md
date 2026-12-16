# Flycast isolado para o Demo Disc

O lançador usa WSL Ubuntu-24.04 x86-64, namespaces privados de rede e montagem, Xvfb com autenticação, SDL dummy e renderização por software. A coleta lê apenas a janela pertencente ao PID do Flycast no Xvfb isolado. Na prévia, duas janelas de 640 × 480 ficam lado a lado nesse display privado para evitar sobreposição. Não há captura da área de trabalho nem transmissão.

## Insumos locais

No mesmo nível do checkout, a pasta builds/helengine-dc/runtime-20261216 deve conter os binários Linux flycast e emucap-mcp e a árvore deps do [manifesto](pinned.sha256). Eles correspondem ao Flycast da prova Replay e ao MCP d1d301c da prova Timeline. O ELF de calibração replay.elf é o helengine_dc.runtime.elf do Replay. O diretório irmão builds/helengine-n64/code-runtime-20261216 fornece o [conjunto Xvfb](display.sha256) em deps e a raiz de adaptadores pinned/repo-root. A árvore original e as bibliotecas do sistema permanecem intactas.

Para recompor as bibliotecas em uma máquina que já tenha a imagem emucap-consoles:v1 da prova, execute `bash export-libs.sh "$REPLAY/pinned"` no host de origem e grave o fluxo binário em uma reserva Sweet Storage. Extraia os arquivos regulares desse pacote em deps, de uma pasta de runtime nova, preservando os caminhos relativos e a permissão de execução do loader. O lançador compara os hashes antes de iniciar o jogo. O repositório mantém apenas scripts, hashes e medições.

Em WSL, na raiz da plataforma, defina HELWORKS_SWEET_TEMP com o caminho da reserva ativa no formato /mnt/c/sweet-temp/... e confira os arquivos sem iniciar o emulador.

~~~bash
bash tools/harness/runtime/run.sh --check
~~~

## Reproduzir a coleta

Depois de preparar o par e o kit, crie os dois ELFs com o comando abaixo no Windows se ainda não existir qualification. A política corresponde aos hashes desses produtos. O build usa o perfil de conversão do Dreamcast e o SDK KOS local. A CLI deste PC não encontrou pwsh para a etapa nativa, executada pelo contêiner KOS da harness.

~~~powershell
py -3.11 -B tools/harness/iteration/dc_native.py --managed --run qualification A B
~~~

Em WSL, com um novo identificador de execução, o comando abaixo inicia os quatro boots do Demo Disc e grava os quadros internos do aplicativo. Ele exige autorização para execução e captura. Use somente no ambiente privado descrito acima.

~~~bash
bash tools/harness/runtime/run.sh -- tools/harness/runtime/record.py dc-code-local-01
~~~

O lançador consulta o serviço Code local via stdio. O primeiro boot grava 450 entradas e quadros, com A nos intervalos 336–350 e 366–380. Cada replay relê a gravação, valida a identidade do ELF e inicia um novo processo. A verificação de estado relê o resultado na RAM do guest congelado. Os pedidos com gravação desconhecida, alvo inválido, arquivo ausente e conteúdo fora do par são testados na primeira sessão. Os artefatos brutos, recibos e vídeos ficam fora do repositório da plataforma. A revisão exige a sequência completa.
