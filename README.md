# Concilia

**[Abrir demonstração interativa](https://arthurfred-dev.github.io/concilia/)** · [Extrato de exemplo](examples/extrato.csv) · [Livro razão](examples/razao.csv)

Dois pagamentos de mesmo valor caíram em dias seguidos. O livro razão mostra dois lançamentos idênticos no mesmo dia. Qual pertence a qual? O Concilia encontra uma combinação de custo mínimo e sinaliza quando outra combinação explica os dados igualmente bem.

O programa compara dois CSVs no computador, sem dependências externas. O relatório permite abrir cada decisão, buscar referências e exportar apenas as linhas visíveis. Os arquivos originais permanecem intactos.

> **English** · An offline Python CLI for bank reconciliation. It computes a maximum-cardinality, minimum-cost one-to-one matching, detects alternative optimal assignments and exports an interactive audit report, CSV and JSON. Run the command below with Python 3.10+ and open `demo/index.html`.

[![Relatório interativo com a cobertura do extrato, as sugestões e os casos pendentes](docs/relatorio.png)](https://arthurfred-dev.github.io/concilia/)

## Executar em menos de um minuto

Com Python 3.10 ou superior, execute na raiz do projeto.

```sh
python -m concilia examples/extrato.csv examples/razao.csv --centavos 1 -o demo
```

Abra `demo/index.html` no navegador. O exemplo usa **dados fictícios**. Dos 20 registros do extrato, 19 encontraram par. O relatório mostra 15 sugestões, quatro pares para revisar e dois registros isolados, um de cada arquivo.

Em **Ver composição**, confira a diferença líquida de R$ 114,73. O par de serviços de nuvem contribui com R$ 0,01. O extrato inclui um rendimento de R$ 24,72 sem correspondente e o razão registra uma saída de R$ 90,00 ausente no extrato. Como o cálculo subtrai o total do razão, essa saída aumenta a diferença em R$ 90,00.

Escolha **Ver só as diferenças** para isolar os três lançamentos. O filtro considera a contribuição de cada linha para a diferença líquida, mesmo quando os valores se compensam no total. A cobertura e os totais dos arquivos permanecem fixos. A busca e o CSV usam a seleção visível.

1. Filtre por **Revisar** e procure `NUV-11`. O extrato e o razão diferem em um centavo.
2. Troque a busca por `Arco`. Abra os pares para ver os candidatos de mesmo custo.
3. Clique em **Exportar CSV** para salvar só as duas linhas selecionadas pelo filtro.

Para comparar com o critério de valor exato, execute o mesmo exemplo sem `--centavos 1` e indique outra pasta com `-o exato`. O par `NUV-11` passa a aparecer como dois registros separados.

## Preparar os CSVs

Use um arquivo por origem, com a mesma conta, moeda e convenção de sinais. O cabeçalho aceita acentos e qualquer ordem de colunas. A codificação é UTF-8, com ou sem BOM. O separador pode ser ponto e vírgula, vírgula ou tabulação.

```csv
id;data;descricao;valor;referencia
E-001;03/11/2026;Pix • Estúdio Ipê;3.240,00;PX0284
E-002;03/11/2026;Papelaria Horizonte;-187,90;
```

| Campo | Regra |
| --- | --- |
| `id` | Texto único dentro do arquivo. Os zeros iniciais são preservados na leitura. |
| `data` | `DD/MM/AAAA` ou `AAAA-MM-DD`. |
| `descricao` | Texto obrigatório. A comparação ignora acentos, caixa e ordem das palavras. |
| `valor` | Entradas positivas e saídas negativas. Aceita `1.234,56`, `1234.56` e inteiros. O valor ambíguo `1.234` gera erro. |
| `referencia` | Opcional. Se preenchida nos dois lados, precisa coincidir, ignorando maiúsculas e minúsculas. |

Os argumentos `--dias` e `--centavos` recebem limites inclusivos. O primeiro admite de 0 a 31 dias corridos, com padrão de 3. O segundo admite de 0 a 100000 centavos, com padrão de 0. A opção `-o` define uma **pasta nova**, por padrão `relatorio`. O programa recusa uma pasta existente para evitar sobrescrita.

| Saída | Uso |
| --- | --- |
| `index.html` | Relatório independente com busca, filtros, critérios e candidatos. Funciona sem servidor. |
| `conciliacao.csv` | Tabela completa em UTF-8 com BOM, separador `;` e vírgula decimal. O campo diferença é o valor do extrato menos o do razão. |
| `conciliacao.json` | Dados estruturados com valores em centavos, tolerâncias, totais, custos e motivos da revisão. |

Os relatórios contêm dados das duas origens. Guarde-os em local adequado e publique apenas exemplos fictícios.

## Como o algoritmo decide

Imagine que o registro A possa usar X ou Y e o registro B só possa usar X. Se A ficar com X por ser a opção mais barata, B ficará sem par. O Concilia escolhe A–Y e B–X porque prioriza o número de pares. Entre soluções com a mesma cobertura, escolhe a de menor custo total.

1. **Candidatos.** [matching.py](concilia/matching.py) separa lançamentos por data e sinal e busca a faixa de valores por pesquisa binária. Um zero só pode formar par com outro zero. Referências conflitantes descartam o par.
2. **Custo.** Cada centavo de diferença soma 100 pontos e cada dia soma 10. Sem referência comum, somam-se `100 + (100 − similaridade)`. A similaridade é o percentual inteiro de Jaccard entre os conjuntos de palavras, arredondado para baixo.
3. **Otimização.** [solver.py](concilia/solver.py) divide o grafo bipartido em componentes independentes. Em cada uma, resolve fluxo de custo mínimo com capacidade unitária, caminhos aumentantes, Dijkstra e potenciais. Todos os valores e custos usam inteiros.
4. **Empates.** O algoritmo calcula as componentes fortemente conexas do grafo residual de custo reduzido zero. Se a aresta reversa de um par pertence a um ciclo desse grafo, existe uma solução igualmente boa sem aquele par. Isso também funciona quando as origens têm tamanhos diferentes.

Recebem o marcador **Revisar** os empates globais, os pares mais caros que a alternativa local do extrato, as diferenças de valor, os intervalos acima de um dia e as descrições com similaridade abaixo de 65% sem referência comum. Os demais pares são sugestões para conferência. A cobertura mede a proporção de registros bancários com par, inclusive os pendentes de revisão.

## Limites e testes

O modelo é um para um. Não agrupa parcelas, rateios ou lotes. Os pesos são heurísticos e podem gerar pares frágeis quando as tolerâncias são amplas. As regras não alteram o sistema contábil. O programa mantém os dados em memória e interrompe a execução acima de 250 mil pares candidatos. Muitos lançamentos repetidos na mesma data tornam o grafo denso e podem elevar o tempo de execução.

```sh
python -m unittest discover -s tests -v
```

A suíte compara o otimizador com uma enumeração exaustiva em 600 grafos pequenos de geração determinística. Verifica também empates, centavos, referências, CSVs inválidos, tratamento de texto em HTML e CSV, execução da CLI e reprodução da demonstração publicada.
