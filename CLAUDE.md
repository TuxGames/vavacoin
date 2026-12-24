# CLAUDE.md — VavaCoin (VVC)

Documento canônico do projeto. As decisões abaixo foram tomadas em conversa e
**não precisam ser relitigadas** — o que precisa de decisão está na seção
"Em aberto", separado de propósito.

**Estado: no ar em `vavacoin.pythonanywhere.com`.** Núcleo monetário, auditoria,
cadastro por convite, carteira, transferência e painel do Banco Central com god
mode. O cassino ainda não existe.

---

## O que é

Economia digital simbólica da **turma ITA**. Moeda própria: **VavaCoin (VVC)**.

É uma cópia em espírito da Sociedade Movida a Benbals, com o mesmo núcleo de
disciplina monetária, mas **sem a seriedade** dos BBL: aqui não há lastro, não
há dinheiro real e ninguém pode perder nada de valor.

**Não tem nenhuma relação com o ITA-IME Analytics.** Site diferente, código
diferente, banco diferente, propósito diferente. A única coisa em comum é o
público.

A graça não é acumular. É a camada social em cima — quem deve pro quem, quem
quebrou no cassino, quem virou o rico da sala.

---

## Regras econômicas invioláveis

O projeto começou com "supply fixo em 5.000, nunca cunhar". **Isso mudou**, por
decisão do dono: o Banco Central pode ajustar o saldo de qualquer pessoa, para
corrigir valor errado, e ajustar para cima é cunhar. O texto abaixo descreve o
que vale hoje, e a mudança está registrada em vez de apagada.

O invariante deixou de ser um **número** e passou a ser uma **propriedade**:
não é mais "existem 5.000", é **"todo centavo tem origem registrada"**.

- **Supply inicial de 5.000 VVC**, criados na gênese, todos de uma vez, no
  Banco Central. O que ainda não foi distribuído fica lá como saldo não emitido
  — não é "dinheiro do BC", é dinheiro que ainda não entrou em circulação.
- **Só o Banco Central emite**, e só pelo ajuste de saldo. Não existe faucet
  automático, quest que paga, nem nada que cunhe sem uma pessoa ter mandado.
- **Emitir é sempre um lançamento no ledger**, com ator e motivo obrigatórios,
  nunca um `UPDATE` em saldo. É isso que mantém a auditoria funcionando: sem
  esse cuidado, cada correção do admin faria o alarme disparar, e alarme que
  dispara à toa é alarme que se aprende a ignorar.
- **O supply é reconstruído, não constante.** `supply_emitido()` soma todo
  lançamento sem origem. O painel mostra inicial, atual e quanto já foi cunhado
  — quem cunha precisa ver o quanto cunhou.
- **Quem entra começa com zero.** O convite dá **entrada**, não dinheiro. Houve
  uma fase em que o resgate sacava 50 do Banco Central; foi removido por decisão
  do dono. O convite continua sendo por pessoa e de uso único — o que ele carrega
  agora é acesso, não valor.
- **Todo VVC que entra em circulação passa por um ajuste do Banco Central**, com
  motivo escrito. A entrada de dinheiro deixou de ser automática e virou decisão
  explícita, uma a uma. Mais controle e mais rastro; também mais trabalho para
  quem administra — ninguém tem nada até o BC dar.
- **Quantas pessoas cabem virou decisão, não divisão.** Enquanto havia saque
  inicial de 50, o supply comportava 100 pessoas por aritmética. Hoje o limite é
  o supply e a vontade do BC.
- **Todo movimento de dinheiro passa por um único caminho** (`mover()`): trava a
  linha, conserva massa, crédito igual a débito. Nenhum caminho paralelo.
- **A emissão é o ramo sem origem do `mover()`**, não um desvio dele: aceita só
  os tipos de `TIPOS_SEM_ORIGEM`, só com o Banco Central como ator, e o `CHECK`
  da tabela repete a regra. A gênese é o primeiro caso desse ramo, e roda uma
  vez só — com ledger vazio e sem Banco Central existente.
- **Conservação de massa é verificável**: a soma de todos os saldos, incluindo
  o do Banco Central, é sempre igual ao **supply emitido segundo o ledger**,
  antes e depois de qualquer operação. É o teste que roda em cima de qualquer
  feature que mexa em dinheiro.

### O que se perdeu, para ninguém redescobrir sozinho

Com o poder de cunhar, "supply fixo" deixa de ser uma garantia do sistema e
passa a ser uma **disciplina do dono**. O código não impede mais a inflação; ele
apenas registra quem a causou e por quê. Se um dia o número em circulação
crescer sem explicação, a resposta está no diário do god mode, não numa trava.

### Conservação de massa não é o mesmo que auditoria

Descoberto ao construir o núcleo, e vale registrar porque é contraintuitivo:
**a soma continuar 5.000,00 não prova que ninguém mexeu.** Quem tira 10 de uma
conta e põe 10 em outra por fora do `mover()` conserva a massa perfeitamente.
A verificação de soma passa; a fraude fica.

Por isso existem duas checagens diferentes, e as duas precisam existir:

- **Conservação** (`verificar_conservacao`): a soma é 5.000,00. Barata, roda em
  cima de toda operação.
- **Auditoria** (`conferir_ledger`): reconstrói cada saldo a partir do zero
  somando o ledger, e compara com o saldo gravado. É o que acusa a troca
  disfarçada, porque nenhuma linha explica a mudança.

O teste que prova isso é `test_auditoria_acusa_troca_disfarcada_que_conserva_a_massa`.
Se alguém um dia achar a auditoria redundante com a conservação, é este
parágrafo e este teste que respondem.

### Por que manter supply fixo mesmo sem lastro

No Benbals a regra existe por causa do lastro em reais. Aqui o lastro não
existe, e a regra **sobrevive por outro motivo**: se dá para cunhar à vontade,
preço deixa de significar alguma coisa e status para de ser escasso. Registrado
porque a razão original não se aplica, e alguém no futuro pode concluir que a
regra também não.

---

## Consentimento

Princípio, não detalhe: **nada acontece com uma pessoa sem que ela tenha pedido.**

- **Cadastro manual.** Ninguém é inscrito automaticamente, nem importado de
  lista, nem criado a partir do ITA-IME Analytics.
- **Ranking sem obrigatoriedade.** Aparecer com o nome é escolha de cada um,
  inclusive de quem está em primeiro. Considerou-se obrigar os três primeiros a
  ficarem públicos; **descartado** por contradizer este princípio e por criar um
  incentivo torto — quem não quer aparecer perderia de propósito ou torraria
  dinheiro antes do corte.

---

## O que fica de fora, e por quê

O corte não é sobre a mecânica ser ruim. É sobre o contrato social ser outro:
entre onze amigos as pessoas consentiram sendo amigas; numa turma de setenta
ninguém consentiu em nada.

- **Multa e "roubar".** Entre amigos é piada; numa turma grande é tirar coisa de
  alguém com placar público, e encontra sozinho quem é mais fácil de mexer.
- **Títulos e Monarca.** Hierarquia pública explícita muda de sabor quando já
  existe um ranking de notas pairando sobre a sala.
- **Empresas, cotas, dividendos.** Não no dia zero. Talvez depois — ver
  "Em aberto".

---

## Cassino

**Fica.** O cassino se chama **Caladinho**; os jogos dentro dele são **mines**
e **roleta**. Fica no site oficial.

- **Dono: o autor do projeto** (decisão explícita, revisitável).
- **O saldo da casa é visível por interruptor**, no painel do Banco Central: o
  dono liga e desliga quando quiser. A recomendação original era "público
  sempre", pelo argumento de que o escondido vira suspeita que o dono não
  consegue desprovar — ele preferiu decidir caso a caso, e a escolha é dele.

### Mines — parâmetros fechados

- Multiplicador **máximo 25×**, com **saque forçado** ao atingi-lo. Sem isso,
  alguém continuaria abrindo casas acima do que a casa cobriu na aposta, que é
  exatamente o buraco que o teto existe para fechar.
- **Aposta máxima = saldo da casa ÷ 50**, que é a regra do dono ("25× a aposta
  tem que ser menor que 50% do cassino"). Implementada pela **exposição real da
  rodada**, não pelo 25 fixo: se a tabela mudar, o teto acompanha em vez de
  virar mentira. Conferida na aposta **e** antes de pagar — entre as duas pode
  ter entrado outra rodada.
- **Verificação justa desde o primeiro dia.** Antes da rodada o servidor mostra
  o hash de um segredo; o **jogador contribui com uma semente**; as bombas saem
  de `(segredo, semente, nonce)`; no fim o segredo é revelado e existe tela para
  conferir. A semente do jogador é a peça que fecha o buraco de verdade — sem
  ela o servidor poderia sortear muitos tabuleiros e escolher o pior.
  **Existe desde dezembro de 2026** (`vavacoin/justo.py`), e vale também para
  torre e dados. No crash a rodada é de todos, então são só o hash antes e o
  segredo depois, sem semente de jogador.
- Hash prova que o tabuleiro não mudou; **não** prova que o pagamento é justo.
  Por isso a tabela de multiplicadores fica visível na tela.
- Resultado decidido **no servidor**, nunca no navegador. Rodada resolve **uma
  vez só**, com trava de status. Aposta e prêmio são **dois lançamentos** no
  ledger, via `mover()`.

### O problema que o cassino cria, e como ele se resolve

Com supply fixo e nenhum faucet, **qualquer vantagem da casa termina do mesmo
jeito**: todo o dinheiro da turma na conta do dono. Não é risco, é aritmética;
só depende de quanto tempo.

Tirar o cassino do banco central muda **quem** acumula, não o fato de que
alguém acumula.

A saída escolhida: **o dono gastando é o faucet.** O cassino puxa dinheiro para
o dono, e o dono devolve à circulação pagando gente, comprando coisa e bancando
prêmio. O ralo vira ciclo, e o dono ganha um papel dentro do jogo em vez de ser
só o administrador. **Se o dono não gastar, a economia trava nele e acaba.**

Alternativas consideradas e não escolhidas, registradas para não serem
redescobertas: vantagem zero (o que entra sai integralmente como prêmio) e
separar autoria de propriedade (o autor escreve, outro jogador é o dono —
sorteado, leiloado ou rotativo).

---

## Ordem de implantação

**Resolvido: o colégio liberou.** O dono conversou com a escola, que entendeu
que a mini-economia não tem relação com o ITA-IME Analytics, não envolve
dinheiro real e não expõe dado pessoal. O cassino deixou de estar bloqueado por
ordem.

O bloqueio existia por percepção, não por código: mines e cassino eram
exatamente a tela que o coordenador não deveria ver enquanto o jurídico do GGE
analisava o ITA-IME. Registrado porque a preocupação era legítima e a resposta
dela também.

---

## Decisões de escopo

**Não existe loja no site.** A moeda serve para pagar coisa da vida real entre
as pessoas — explicar uma questão, o lugar na fila, uma aposta boba — e o site
apenas registra a transferência. Mais fácil de construir e é o que já funciona
no Benbals.

Consequência a ter em mente: com isso, o **único sumidouro é o cassino** e o
**único faucet é o dono gastando**. Toda a saúde da economia depende desses
dois, e o segundo depende de uma pessoa lembrar de gastar.

**Sem temporada. A economia é contínua**, com reset se e quando fizer sentido.

O reset precisa existir como **operação de verdade** — devolve tudo ao banco
central e redistribui os 50 —, não como SQL improvisado no dia. Alterar saldo
por fora é exatamente como o Benbals ganhou o bug que faz saldo sumir. Se é
para poder resetar, o reset é uma feature, com teste de conservação de massa
antes e depois.

**Tudo volta ao Banco Central, sem exceção — inclusive o dono do cassino.**
Isso faz do reset o mecanismo real contra a concentração, no lugar da temporada
que foi descartada: o dinheiro acumula até alguém decidir que já chega.

**O reset só recolhe; não redistribui nada por padrão.** Com o fim do saque
inicial deixou de existir um valor óbvio para devolver. O parâmetro continua lá,
então o BC pode redistribuir um valor se quiser — mas é um número que ele
escolhe na hora, não uma constante escondida no código.

Se um dia voltar a redistribuir, que seja **a quem tem convite resgatado** e não
a quem tem conta: por conta, criar conta depois do reset viraria jeito de sacar
de novo, e o reset viraria faucet.

## Governança

O **Banco Central** é a autoridade do jogo: emite convite, cria conta, roda a
gênese e executa o reset. Não existe outro papel de administrador.

Cuidado que vem de erro já cometido no Benbals: o BC é ao mesmo tempo uma conta
de dinheiro e o poder administrativo. **Quem entrar nele é dono de tudo.** Lá,
contas de sistema autenticam com senha em texto puro e dá para esvaziar o caixa
de uma empresa entrando na conta dela. Aqui: senha com hash como qualquer conta.
Considerou-se o BC não autenticar pela tela; o dono decidiu que ele **entra e
tem god mode**. A senha se define só por `flask senha-bc`, e trocá-la derruba as
sessões abertas.

**Projeto novo, sem fork do Benbals.** Reaproveita os conceitos e a disciplina
do núcleo monetário, não os arquivos.

**Desenvolvimento local primeiro.** A publicação vai para uma segunda conta
gratuita do PythonAnywhere, criada quando o projeto estiver pronto para subir —
o plano gratuito dá um web app por conta e o Benbals já ocupa o primeiro.

---

## Em aberto

Nada bloqueando. As cinco decisões pendentes foram fechadas.

---

## Se for reaproveitar código do Benbals, corrigir antes

Dois bugs conhecidos, confirmados por leitura do código:

- **`delete_user` faz o saldo da pessoa sumir**, o que quebra o invariante de
  supply. Hoje ele não quebra na prática só porque estoura em erro de chave
  estrangeira antes de terminar, em dezoito tabelas. Quem "consertar" as FKs
  sem olhar isso destrava o vazamento.
- **Contas de tesouraria autenticam**, com senha em texto puro — dá para entrar
  na conta de uma empresa e esvaziar o caixa.

Herdar o núcleo monetário sem herdar esses dois é o mínimo.
