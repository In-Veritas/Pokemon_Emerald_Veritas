# Revisão de manutenção do Pokémon Emerald Veritas

A referência foi a branch `main` no commit `56f3bcbb8116f9dfc0e6a5bde578aba597c79e99`.
A revisão se concentrou no carregamento de saves, nas ferramentas de edição, nas ligações do PokéNav, no calendário e no cálculo de EVs. O critério de equivalência foi preservar o resultado dos fluxos válidos. Corrigir uma ligação descartada, recusar um índice inválido ou cancelar uma oferta vencida muda o comportamento nesses casos.

## Resultados

| Verificação | Resultado |
| --- | --- |
| Compilação padrão com agbcc | Compilação limpa e incremental produziram o mesmo arquivo revisado |
| Dados do save | Os 56 bytes da tabela de setores, os tamanhos e endereços de `gSaveblock1`, `gSaveblock2` e `gPokemonStorage` coincidiram |
| Inicialização no mGBA | 1.800 quadros de 240 × 160 pixels com RGB idêntico em cada posição |
| PokéNav | Para 64 contatos × 32 sementes, as 2.048 ligações feitas pelo jogador deram o mesmo texto, retorno e estado final do gerador aleatório |
| EVs | Os 100 bytes de cada Pokémon coincidiram em 2.880 cenários com 12 espécies derrotadas, três datas, aniversário ligado ou desligado, oito combinações de bônus e cinco distribuições iniciais |
| Relógio | Os 36.525 dias de 2000 a 2099 coincidiram com a contagem civil. O calendário virtual separado usa um ano fixo de 365 dias |
| Testes automatizados | Os 15 testes passaram, incluindo leitura de flash simulada, estrutura compilada e edição de saves sintéticos |

O teste de desempenho contou as instruções de uma chamada de `MonGainEVs` no Unicorn, com a Pokédex Nacional ativa, espécie 1 nos dois lados, EVs zerados, 2 de janeiro e nenhum bônus. Foram **32.346 antes e 9.698 depois**, redução de 70,0%. A leitura física do relógio foi substituída por uma data controlada. A contagem exclui a preparação dos dados e a leitura posterior do resultado. A medição vale para esse caso e não estima o FPS ou o tempo de bateria.

| Medida em bytes | Original | Revisão |
| --- | ---: | ---: |
| ROM ocupada segundo o linker | 16.187.524 | 16.187.300 |
| Arquivo final com preenchimento | 16.777.216 | 16.777.216 |
| EWRAM | 253.204 | 253.204 |
| IWRAM | 31.420 | 31.420 |

A alteração do código ARM mudou o binário. O SHA-256 da referência foi `2196eaf4bc997b466088a1bfd4c66a0fb4a13c6bfd5fa09b74f2d4d311a21912`. O da revisão foi `a61a06657b4e7044315d3a74b504458d63edc88e28eed70f22c16a11f1821ea8`.

## Alterações por commit

### Compilação · 7c063ea1 e 7245dee8

- `tools/mapjson/json11.cpp` inclui explicitamente `stdint.h` para resolver o erro de `uint8_t` com G++ 15.2. Para compilar o original, passei esse cabeçalho pela linha de comando apenas ao mapjson. Com a correção isolada, a ROM ficou idêntica à referência.
- Completei a última linha de `asm/macros/battle_ai_script.inc` e retirei a tabulação solta no fim de `sym_ewram.txt`. Os dois avisos de fim de arquivo sumiram.

### PokéNav · bd643423

- `src/match_call.c`, `include/match_call.h` e `src/pokenav_match_call_list.c` usam o índice compartilhado pelas tabelas de revanche e diálogo. O ID de treinador de Wilton é 78, valor também usado para indicar o fim da tabela. No cenário de aniversário com ele como único contato e semente 1, a seleção retornava falso. Agora seleciona o índice 8 e prepara a mensagem de aniversário.
- Retirei a busca sem limite por ID. Há validação do índice, verificação do tamanho da tabela durante a compilação e teste da ordem dos 64 contatos. As ligações especiais continuam fora da tabela.
- A seleção especial acontece antes de contar os registrados. A escolha de revanche apura quantidade e posição do treinador numa única passagem e trata a lista vazia antes do módulo. A ligação feita pelo jogador só verifica a revanche uma vez antes do sorteio casual.
- Atualizei os comentários e `docs/POKENAV_CALLS.md` para descrever as probabilidades já usadas pelo código e a nova passagem de índices.

### Relógio, eventos e EVs · 2aa0aed5

- `src/rtc.c` protege o acesso à tabela de meses, recusa dia zero, hora 24 e minuto ou segundo 60 e usa a data de reserva se a inicialização do chip falhar. A contagem dos anos completos do RTC passou de um laço a uma fórmula para 2000–2099. Mantive a fórmula da semente aleatória nos relógios válidos.
- `src/field_specials.c` e `include/field_specials.h` validam datas compactadas do calendário e do aniversário. Um valor inválido é tratado como ausente e pode ser cadastrado novamente. A consulta das datas especiais respeita o desbloqueio da Pokédex Nacional.
- A Rota 117, a consulta geral de eventos, os encontros de `src/wild_encounter.c` e os bônus de shiny de `src/pokemon.c` reaproveitam uma leitura da data por decisão. Os sorteios de encontro mantêm a ordem. Os bônus de aniversário e aniversário do save mantêm seus controles próprios.
- `MonGainEVs` calcula Pokérus, calendário, item e Training Day uma vez por ganho. Aplica os limites individuais e total na ordem dos atributos e evita regravar EVs inalterados.
- A oferta mensal de Slateport usa uma data consistente. Se o dia ou o item mudar durante a confirmação, `data/maps/SlateportCity/scripts.inc` volta à loja sem cobrar. O teste simula a virada do dia com a oferta aberta.

### Leitura dos saves · 9e572358

- `src/save.c` valida os dois slots com a mesma rotina. O identificador do setor fica fora do checksum dos dados. Agora o jogo verifica se ele está entre 0 e 13 antes de usá-lo para deslocar bits ou escolher o destino da cópia.
- O índice de rotação só é atualizado após verificar o setor de SaveBlock2. Mantive o cálculo do checksum na cópia mesmo com flash vazia. Uma tentativa de pular esse trabalho adiantou a introdução em um quadro e foi revertida.
- A versão do save permanece 5. Não foram adicionadas variáveis, flags ou campos persistentes.

### Ferramentas de save · 6194c548

Os valores abaixo vieram do compilador ARM com os cabeçalhos do projeto. Comentários herdados e o alinhamento de estruturas no computador podem dar endereços diferentes.

| Campo no SaveBlock1 | Posição anterior no editor | Posição conferida |
| --- | --- | --- |
| Flags | `0x1270` | `0x13D8` |
| Estatísticas | `0x159C` e busca por valores plausíveis | `0x1714` |
| TV | `0x260C` | `0x2804` |
| PokéNews | `0x2990` | `0x2B88` |
| Batalhas por link | `0x3198` | `0x3188` |
| Presente de mistura de registros | `0x3B14` | `0x39E4` |
| Lilycove Lady | `0x3B58` | `0x3A28` |
| Nomes de treinadores | `0x3BA0` | `0x3A68` |

- `tools/save_editor.py` usa o endereço fixo das estatísticas e a chave de cada slot. Corrigi a flag de conclusão do jogo para `0x8C4`, o limite de horas do Hall da Fama e a leitura das tendências de Dewford. Os nomes de concursos começam nos bytes 11 e 22. O nome na base secreta ocupa sete bytes. Usar oito podia sobrescrever o primeiro byte do ID do dono.
- A correção aproximada de nomes exige sinais de corrupção. O editor verifica o nome do segundo slot antes de replicar esse reparo. Ele recusa edições estruturadas em slots danificados ou de versão diferente, mantendo as operações de setor e checksum para diagnóstico manual.
- `tools/repair_bad_egg_save.py` usava `0x13C8` para as flags. Agora usa `0x13D8`, com tamanho `0x138` e flags de Pokémon e Pokédex em `0x8C0` e `0x8C1`. O reparador exige a versão 5, confere os 14 setores completos, mantém o backup, evita gravar se nada mudou e impede que a limpeza deixe a equipe vazia.
- Ambos os utilitários consideram checksums e a virada do contador de 32 bits na escolha do slot. Os testes usam arquivos temporários gerados do zero, incluindo um Goldeen danificado na última posição do PC. Não usei saves pessoais.

## Como repetir

O commit `8c4557de` adiciona os testes em `tests/`. Usei Linux x86-64, Python 3.14, Unicorn 2.1.4, mGBA 0.10.5, binutils ARM 2.45.50 e agbcc `da598c1d918402c42c0c0d7128ba14567f3175e9`. A compilação padrão está descrita em `INSTALL.md`. A suíte usa a ROM e os símbolos do ELF gerados juntos.

```sh
make -j8
python3 -B -m unittest discover -s tests -v
```

Para comparar, guarde os arquivos `.elf` e `.gba` de `56f3bcbb` no mesmo diretório com o mesmo nome base. Com G++ 15, execute `make -C tools/mapjson CXX="g++ -include stdint.h"` antes de compilar esse commit. Na revisão, com os cabeçalhos do mGBA disponíveis, execute os comandos abaixo ajustando o caminho da referência.

```sh
ref=/caminho/da/referencia/Pokemon_Emerald_Veritas
python3 -B tests/compare_veritas.py "$ref.elf"
cc -O2 tests/compare_boot.c -lmgba -o /tmp/compare_boot
/tmp/compare_boot "$ref.gba" Pokemon_Emerald_Veritas.gba
```

O comparador do mGBA usa relógio fixo, sem save, e pressiona A durante três quadros a cada 40 a partir do quadro 480. Compara os canais RGB exibidos. Os testes de funções ARM simulam o relógio e a leitura da flash onde necessário.

## Limites e pontos em aberto

- As verificações cobrem os caminhos descritos. Faltam partidas completas, link por cabo e wireless, migrações em cartucho, sincronização de áudio e medições de tempo em GBA físico.
- A compilação limpa ainda emite os mesmos 43 avisos de metadados PNG `bKGD: invalid index` da referência. Não alterei imagens, música ou tabelas de balanceamento.
- `rom.sha1` aponta para `pokeemerald.gba`. A verificação usou a compilação do próprio Veritas como referência.
- Em `src/random.c`, `RandomWeightedIndex` compara um sorteio iniciado em zero com o acumulado usando `<=`. Isso favorece a primeira faixa em uma unidade quando há várias faixas positivas. Mantive esse comportamento porque mudar a distribuição das emoções do acompanhante afetaria resultados válidos.
