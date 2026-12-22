"""O Caladinho na web.

Sem JavaScript: cada casa do tabuleiro é um formulário que posta a posição, e
a página recarrega com o que o servidor decidiu. A CSP do projeto não permite
script embutido, e o jogo não precisa de um — o resultado nunca foi do
navegador de qualquer forma.

``GET`` nunca cria rodada nem sorteia nada: recarregar a página retoma a mesma
rodada ativa, com as mesmas minas e as mesmas casas abertas. Sair e voltar não
escapa de mina nem gera tabuleiro novo.
"""

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from ..caladinho import (
    aportar,
    casa,
    conferir,
    criar_rodada,
    criar_rodada_crash,
    criar_rodada_torre,
    abrir_porta,
    expirar_mines_abandonadas,
    expirar_torres_abandonadas,
    hash_da_vez,
    historico_crash,
    historico_dados,
    historico_torre,
    jogar_dados,
    ultima_rodada_dados,
    visao_da_rodada_dados,
    rodada_torre_ativa,
    sacar_torre,
    ultima_rodada_torre,
    visao_da_rodada_torre,
    liquidar_crash_vencido,
    rodada_crash_ativa,
    ultima_rodada_crash,
    ultimas_rodadas,
    visao_da_rodada_crash,
    visao_do_ciclo,
    dono,
    exposicao_comprometida,
    historico,
    limite_de_aposta,
    livre_para_retirar,
    lucro_do_dono,
    retirar,
    retirar_do_caixa,
    revelar_casa,
    rodada_ativa,
    rodada_para_conferir,
    ultima_rodada,
    visao_da_rodada,
)
from ..erros import ErroDeJogo, ErroMonetario, SemRodadaAtiva, ValorInvalido
from ..formularios import FormularioCaixaDoDono
from ..extensoes import db
from ..mines import (
    CASAS,
    MAX_MINAS,
    MIN_MINAS,
    TETO_DO_MULTIPLICADOR,
    tabela_de_multiplicadores,
)
from ..crash import (
    ALVO_MINIMO,
    TETO_DO_MULTIPLICADOR as TETO_CRASH,
)
from ..dados import (
    MENOR,
    SENTIDOS,
    chance as chance_dos_dados,
    limites_do_alvo,
    multiplicador_pagavel as multiplicador_pagavel_dados,
    tabela_de_multiplicadores as tabela_dos_dados,
)
from ..dinheiro import quantizar_para_baixo
from ..torre import (
    MAX_PORTAS,
    MIN_PORTAS,
    TETO_DO_MULTIPLICADOR as TETO_TORRE,
    tabela_de_multiplicadores as tabela_da_torre,
)
from ..tributo import inicio_do_periodo, liquidar, panorama
from ..jogos import (
    JOGOS,
    definir_ligado,
    ligado,
    ligados,
    todos as jogos_no_ar,
)
from ..modelos import (
    CHAVE_CAIXA_VISIVEL,
    RodadaDados,
    RodadaMines,
    RodadaTorre,
    config_ligada,
)
from ..vantagem import (
    MAXIMA,
    MINIMA,
    definir_vantagem,
    fator_de,
    todas as vantagens_vigentes,
    vantagem as vantagem_do_jogo,
)

bp = Blueprint("caladinho", __name__, url_prefix="/caladinho")


@bp.before_request
@login_required
def exigir_jogador():
    """O cassino é para quem está na economia."""
    return None


def _caixa_visivel():
    """O saldo da casa aparece? Interruptor do painel do Banco Central."""
    conta = casa()
    if conta is None or not config_ligada(CHAVE_CAIXA_VISIVEL, padrao=False):
        return None
    return conta.saldo


def _eh_dono():
    conta = dono()
    return conta is not None and conta.id == current_user.id


#: Cabeçalho que o ``jogo.js`` manda para pedir a tela em vez do redirect.
CABECALHO_PARCIAL = "X-VavaCoin-Parcial"


def _pediu_parcial():
    return request.headers.get(CABECALHO_PARCIAL) == "1"


def _depois_do_clique(vista, destino, **argumentos):
    """A resposta de um POST de jogo: a tela pronta, ou o redirect de sempre.

    **Só o transporte muda.** O resultado continua sendo decidido no servidor,
    a rodada continua resolvendo uma vez só com trava de estado, e o dinheiro
    continua passando por ``mover()``. O que este atalho evita é a segunda
    viagem: sem ele, cada clique é POST, redirect e GET — duas idas ao
    servidor, numa rede de celular, para mostrar uma casa aberta.

    Sem JavaScript nada disso acontece: o cabeçalho não vem, e a resposta é o
    mesmo POST-redirect-GET de antes. É de propósito que o caminho antigo
    continue sendo o padrão — ele é o que funciona quando tudo falha.

    A tela renderizada é a **mesma função do GET**, sem parâmetro nenhum: ela
    já sabe resolver "rodada ativa → última encerrada" sozinha, que é a
    correção do tabuleiro em branco. Se dependesse do ``?rodada=`` do
    redirect, este atalho reabriria aquele bug.
    """
    if _pediu_parcial():
        return vista()
    return redirect(url_for(destino, **argumentos))


def _hash_da_aposta():
    """O hash que o formulário promete. Grava se a pessoa ainda não tinha um.

    É a única coisa que o GET escreve, e não decide nada: o segredo só vira
    jogo com a aposta e a semente dela.
    """
    prometido = hash_da_vez(current_user)
    db.session.commit()
    return prometido


def _exigir_jogo_no_ar(jogo):
    """Jogo desligado não tem rota. O dono continua vendo, para conferir.

    Esconder o link do lobby não seria tranca nenhuma: quem já tem o endereço
    continuaria apostando. Quem fecha o jogo é isto.
    """
    if not ligado(jogo) and not _eh_dono():
        abort(404)


@bp.route("/")
def lobby():
    return render_template(
        "caladinho.html",
        caixa=_caixa_visivel(),
        eh_dono=_eh_dono(),
        no_ar=ligados(),
    )


@bp.route("/casa")
def painel_da_casa():
    """A tela do dono: caixa, comprometido, livre e lucro."""
    if not _eh_dono():
        abort(403)

    conta = casa()
    return render_template(
        "caladinho_casa.html",
        caixa=conta.saldo,
        comprometido=exposicao_comprometida(),
        livre=livre_para_retirar(),
        lucro=lucro_do_dono(),
        desde=conta.dono_desde,
        formulario=FormularioCaixaDoDono(),
        jogos=JOGOS,
        vantagens=vantagens_vigentes(),
        no_ar=jogos_no_ar(),
        **_panorama_do_periodo(),
        vantagem_min=MINIMA,
        vantagem_max=MAXIMA,
    )


def _periodo_pedido():
    """O período que a tela está olhando, vindo da query string.

    Datas nunca no código: o combinado de hoje é 3 a 12 de setembro, mas isso
    é escolha de quem opera, não constante. Sem parâmetro, os últimos 30 dias
    — janela que mostra alguma coisa sem fingir que sabe o acordo.
    """
    from datetime import datetime, timedelta, timezone

    from ..modelos import agora

    def ler(nome, padrao):
        cru = (request.args.get(nome) or "").strip()
        if not cru:
            return padrao
        try:
            return datetime.fromisoformat(cru).replace(tzinfo=timezone.utc)
        except ValueError:
            return padrao

    fim = ler("fim", agora())
    inicio = ler("inicio", fim - timedelta(days=30))
    return inicio, fim


def _panorama_do_periodo():
    inicio, fim = _periodo_pedido()
    visao = panorama(inicio, fim)
    return {
        "periodo_inicio": inicio,
        "periodo_fim": fim,
        "por_reino": visao["reinos"],
        "fora_de_reino": visao["fora_de_reino"],
    }


@bp.route("/casa/aportar", methods=["POST"])
def casa_aportar():
    formulario = FormularioCaixaDoDono()
    if not _eh_dono():
        abort(403)
    if not formulario.validate_on_submit():
        flash(" ".join(m for c in formulario for m in c.errors), "erro")
        return redirect(url_for("caladinho.painel_da_casa"))

    try:
        aportar(current_user, formulario.valor.decimal)
        db.session.commit()
        flash(f"Aportou {formulario.valor.decimal} VVC.", "ok")
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return redirect(url_for("caladinho.painel_da_casa"))


@bp.route("/casa/retirar", methods=["POST"])
def casa_retirar():
    formulario = FormularioCaixaDoDono()
    if not _eh_dono():
        abort(403)
    if not formulario.validate_on_submit():
        flash(" ".join(m for c in formulario for m in c.errors), "erro")
        return redirect(url_for("caladinho.painel_da_casa"))

    try:
        retirar_do_caixa(current_user, formulario.valor.decimal)
        db.session.commit()
        flash(f"Retirou {formulario.valor.decimal} VVC.", "ok")
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return redirect(url_for("caladinho.painel_da_casa"))


@bp.route("/casa/vantagem/<jogo>", methods=["POST"])
def casa_vantagem(jogo):
    """Salva a vantagem de um jogo. Editar na linha e salvar, nada mais.

    Mesmo formato do ajuste de saldo do painel do Banco Central, e pelo mesmo
    motivo: o dono reclamou que mudar número por caminho longo dá trabalho
    demais. Sem modal, sem confirmação, sem segundo passo.
    """
    if not _eh_dono():
        abort(403)
    try:
        nova = definir_vantagem(jogo, request.form.get("vantagem"), current_user)
        db.session.commit()
        flash(f"Vantagem do {jogo}: {nova}%.", "ok")
    except (ValorInvalido, ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return redirect(url_for("caladinho.painel_da_casa"))


@bp.route("/casa/imposto/<int:reino_id>", methods=["POST"])
def casa_imposto(reino_id):
    """Envia o imposto do período para o cofre daquele reino.

    Não desconta nada sozinho: o valor é calculado e fica na tela, e sai só
    quando o dono aperta. A liquidação marca o período, então o mesmo lucro
    não é cobrado de novo no próximo clique.
    """
    from ..modelos import Reino

    if not _eh_dono():
        abort(403)
    reino = db.session.get(Reino, reino_id)
    if reino is None:
        abort(404)

    # O começo não vem da URL: é o fim da última liquidação deste reino. A
    # rota nem oferece a chance de mandar outro — e, se mandasse, `liquidar`
    # recusaria do mesmo jeito.
    _, fim = _periodo_pedido()
    try:
        linha = liquidar(reino, inicio_do_periodo(reino), fim, current_user)
        db.session.commit()
        flash(f"{reino.nome}: {linha.imposto} VVC de imposto.", "ok")
    except (ValorInvalido, ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return redirect(url_for("caladinho.painel_da_casa"))


@bp.route("/casa/jogo/<jogo>", methods=["POST"])
def casa_jogo(jogo):
    """Liga ou desliga um jogo. Editar na linha e salvar, como a vantagem.

    Desligar **liquida as rodadas abertas** daquele jogo antes de fechar a
    rota: senão o caixa ficaria preso pela exposição de rodadas que ninguém
    mais consegue encerrar, e quem estava jogando perderia o multiplicador
    que já era dele.
    """
    if not _eh_dono():
        abort(403)
    try:
        novo = definir_ligado(jogo, request.form.get("ligado") == "1", current_user)
        db.session.commit()
        flash(f"{jogo}: {'no ar' if novo else 'fora do ar'}.", "ok")
    except (ValorInvalido, ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return redirect(url_for("caladinho.painel_da_casa"))


@bp.route("/mines")
def mines():
    """A rodada ativa, o resultado da última encerrada, ou o formulário.

    A ordem é essa, e a última encerrada entra por padrão de propósito: o
    resultado não pode depender de o navegador ter chegado com o ``?rodada=``
    do redirect. Reenviar o POST do clique, recarregar a página ou voltar pelo
    lobby chegam aqui sem parâmetro nenhum, e antes disso a tela respondia com
    tabuleiro fechado — o mesmo desenho de rodada nova, o que fazia parecer que
    o jogo tinha travado com a aposta cobrada.

    ``?nova=1`` é o caminho de volta ao formulário de aposta, e é para onde
    aponta o "Jogar de novo". ``?rodada=`` abre uma encerrada específica. Em
    nenhum caso o GET cria ou sorteia coisa alguma.

    O que o GET faz é varrer rodada abandonada, que não é sortear nem decidir:
    é fechar o que já passou do prazo, pagando o conquistado, para o caixa da
    casa não ficar preso por quem fechou a aba.
    """
    _exigir_jogo_no_ar("mines")
    try:
        expirar_mines_abandonadas()
        db.session.commit()
    except (ErroDeJogo, ErroMonetario):
        db.session.rollback()

    rodada = rodada_ativa(current_user)

    encerrada_id = request.args.get("rodada", type=int)
    if rodada is None and encerrada_id is not None:
        encerrada = db.session.get(RodadaMines, encerrada_id)
        if encerrada is None or encerrada.jogador_id != current_user.id:
            abort(404)
        rodada = encerrada
    elif rodada is None and not request.args.get("nova"):
        rodada = ultima_rodada(current_user)

    minas = request.args.get("minas", type=int) or 3
    minas = min(max(minas, MIN_MINAS), MAX_MINAS)
    if rodada is not None:
        minas = rodada.minas_escolhidas

    # A tabela na tela tem que ser a que vale para ESTA rodada. Com rodada
    # aberta é a congelada nela; sem rodada, a vigente — que é a que a próxima
    # aposta vai congelar.
    vantagem = rodada.vantagem if rodada is not None else vantagem_do_jogo("mines")

    return render_template(
        "mines.html",
        rodada=visao_da_rodada(rodada),
        casas=CASAS,
        minas=minas,
        min_minas=MIN_MINAS,
        max_minas=MAX_MINAS,
        teto=TETO_DO_MULTIPLICADOR,
        vantagem=vantagem,
        tabela=tabela_de_multiplicadores(minas, fator_de(vantagem)),
        aposta_max=limite_de_aposta(),
        caixa=_caixa_visivel(),
        historico=historico(current_user),
        hash=_hash_da_aposta() if rodada is None else None,
    )


@bp.route("/mines/comecar", methods=["POST"])
def comecar():
    _exigir_jogo_no_ar("mines")
    try:
        criar_rodada(
            current_user,
            (request.form.get("aposta") or "").strip().replace(",", "."),
            request.form.get("minas"),
            semente=request.form.get("semente"),
            hash_visto=request.form.get("hash"),
        )
        db.session.commit()
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(mines, "caladinho.mines")


@bp.route("/mines/revelar", methods=["POST"])
def revelar():
    _exigir_jogo_no_ar("mines")
    encerrada = None
    try:
        rodada = revelar_casa(current_user, request.form.get("casa"))
        db.session.commit()
        if rodada.encerrada:
            # Leva para a tela do resultado: quem perdeu tem que poder ver
            # onde estavam as minas.
            encerrada = rodada.id
    except SemRodadaAtiva:
        # O mesmo clique chegou duas vezes — toque duplo, ou o navegador
        # reenviando o POST cuja resposta se perdeu. A rodada foi resolvida
        # pela primeira requisição; o GET cai na última encerrada e mostra o
        # tabuleiro. Reclamar aqui seria acusar a pessoa de um erro que é da
        # rede.
        db.session.rollback()
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(mines, "caladinho.mines", rodada=encerrada)


@bp.route("/mines/retirar", methods=["POST"])
def sacar():
    _exigir_jogo_no_ar("mines")
    encerrada = None
    try:
        rodada = retirar(current_user)
        db.session.commit()
        encerrada = rodada.id
        flash(f"Retirou {rodada.premio} VVC.", "ok")
    except SemRodadaAtiva:
        db.session.rollback()
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(mines, "caladinho.mines", rodada=encerrada)


@bp.route("/crash")
def crash():
    """A rodada de agora, a aposta desta pessoa nela, e o histórico de todos.

    O GET **liquida o que já voou**, de todo mundo e não só de quem abriu a
    tela. Não é sortear na leitura: o desfecho de cada aposta foi decidido no
    instante em que ela entrou, e o tempo só disse quando escrever. Sem isso,
    quem fecha a aba deixa ``premio_maximo`` preso na exposição da casa.
    """
    _exigir_jogo_no_ar("crash")
    try:
        liquidar_crash_vencido()
        db.session.commit()
    except (ErroDeJogo, ErroMonetario):
        db.session.rollback()

    ciclo = visao_do_ciclo()
    db.session.commit()  # a rodada de agora pode ter acabado de nascer

    minha = rodada_crash_ativa(current_user)
    if minha is None:
        ultima = ultima_rodada_crash(current_user)
        # Só vale mostrar o resultado da rodada que a pessoa acabou de ver
        # voar. O de uma hora atrás, aparecendo sozinho ao abrir a tela,
        # parece resultado de uma aposta que ela não fez.
        if ultima is not None and (
            ultima.compartilhada is not None
            and ultima.compartilhada.numero >= ciclo["numero"] - 1
        ):
            minha = ultima

    return render_template(
        "crash.html",
        ciclo=ciclo,
        rodada=visao_da_rodada_crash(minha),
        teto=TETO_CRASH,
        alvo_minimo=ALVO_MINIMO,
        aposta_max=limite_de_aposta(),
        caixa=_caixa_visivel(),
        ultimas=ultimas_rodadas(),
        historico=historico_crash(current_user),
    )


@bp.route("/crash/ciclo")
def crash_ciclo():
    """O relógio da rodada, e o ponto de estouro **só depois da janela**.

    É o único pedido que o navegador faz durante uma rodada: um JSON pequeno,
    uma vez por ciclo, com o relógio do servidor, a fase e — quando já não dá
    mais para apostar — onde o avião explode. Com isso as vinte telas animam a
    mesma curva sem que o servidor guarde nada por jogador.

    **Não aceita número de rodada, e isso é metade da tranca.** Se aceitasse,
    bastaria pedir a próxima para saber o futuro e apostar só quando fosse
    favorável. Aqui só existe uma resposta possível: a de agora.

    Quem decide o que pode sair é :func:`visao_do_ciclo`, não esta rota — a
    regra mora junto do jogo, e não na camada que só serve HTTP.
    """
    _exigir_jogo_no_ar("crash")
    ciclo = visao_do_ciclo()
    db.session.commit()

    return jsonify(
        {
            # Em milissegundos porque é o que o `Date.now()` do navegador fala.
            "agora": int(ciclo["agora"] * 1000),
            "numero": ciclo["numero"],
            "voa_em": ciclo["voa_em"] * 1000,
            "acaba_em": ciclo["acaba_em"] * 1000,
            "dobrar": str(ciclo["dobrar"]),
            "fase": ciclo["fase"],
            "hash": ciclo["hash"],
            "da_para_apostar": ciclo["da_para_apostar"],
            "estouro": None if ciclo["estouro"] is None else str(ciclo["estouro"]),
            "ultimas": [str(r.ponto_de_estouro) for r in ultimas_rodadas()],
        }
    )


@bp.route("/crash/apostar", methods=["POST"])
def crash_apostar():
    """Entra na rodada de agora. Só durante a janela de aposta."""
    _exigir_jogo_no_ar("crash")
    try:
        criar_rodada_crash(
            current_user,
            (request.form.get("aposta") or "").strip().replace(",", "."),
            (request.form.get("alvo") or "").strip().replace(",", "."),
        )
        db.session.commit()
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(crash, "caladinho.crash")


@bp.route("/torre")
def torre():
    """A rodada ativa, o resultado da última encerrada, ou o formulário.

    Mesma ordem do mines e do crash, pela mesma lição: o resultado não pode
    depender de o navegador ter chegado com o ``?rodada=`` do redirect.

    O GET varre as rodadas abandonadas de todo mundo antes de desenhar. Não é
    sortear nem decidir nada — é fechar rodada que já passou da validade,
    pagando o que ela tinha conquistado, para que o caixa da casa não fique
    preso por quem fechou a aba.
    """
    _exigir_jogo_no_ar("torre")
    try:
        expirar_torres_abandonadas()
        db.session.commit()
    except (ErroDeJogo, ErroMonetario):
        db.session.rollback()

    rodada = rodada_torre_ativa(current_user)

    encerrada_id = request.args.get("rodada", type=int)
    if rodada is None and encerrada_id is not None:
        encerrada = db.session.get(RodadaTorre, encerrada_id)
        if encerrada is None or encerrada.jogador_id != current_user.id:
            abort(404)
        rodada = encerrada
    elif rodada is None and not request.args.get("nova"):
        rodada = ultima_rodada_torre(current_user)

    portas = request.args.get("portas", type=int) or 3
    portas = min(max(portas, MIN_PORTAS), MAX_PORTAS)
    if rodada is not None:
        portas = rodada.portas

    vantagem = rodada.vantagem if rodada is not None else vantagem_do_jogo("torre")

    return render_template(
        "torre.html",
        rodada=visao_da_rodada_torre(rodada),
        portas=portas,
        min_portas=MIN_PORTAS,
        max_portas=MAX_PORTAS,
        teto=TETO_TORRE,
        vantagem=vantagem,
        tabela=tabela_da_torre(portas, fator_de(vantagem)),
        aposta_max=limite_de_aposta(),
        caixa=_caixa_visivel(),
        historico=historico_torre(current_user),
        hash=_hash_da_aposta() if rodada is None else None,
    )


@bp.route("/torre/comecar", methods=["POST"])
def torre_comecar():
    _exigir_jogo_no_ar("torre")
    try:
        criar_rodada_torre(
            current_user,
            (request.form.get("aposta") or "").strip().replace(",", "."),
            request.form.get("portas"),
            semente=request.form.get("semente"),
            hash_visto=request.form.get("hash"),
        )
        db.session.commit()
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(torre, "caladinho.torre")


@bp.route("/torre/abrir", methods=["POST"])
def torre_abrir():
    _exigir_jogo_no_ar("torre")
    encerrada = None
    try:
        rodada = abrir_porta(current_user, request.form.get("porta"))
        db.session.commit()
        if rodada.encerrada:
            # Leva para a tela do resultado: quem perdeu tem que poder ver
            # onde estavam as armadilhas.
            encerrada = rodada.id
    except SemRodadaAtiva:
        # O mesmo clique chegou duas vezes — toque duplo, ou o navegador
        # reenviando o POST cuja resposta se perdeu. A rodada já foi
        # resolvida; reclamar seria acusar a pessoa de um erro que é da rede.
        db.session.rollback()
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(torre, "caladinho.torre", rodada=encerrada)


@bp.route("/torre/sacar", methods=["POST"])
def torre_sacar():
    _exigir_jogo_no_ar("torre")
    encerrada = None
    try:
        rodada = sacar_torre(current_user)
        db.session.commit()
        encerrada = rodada.id
        flash(f"Retirou {rodada.premio} VVC.", "ok")
    except SemRodadaAtiva:
        db.session.rollback()
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(torre, "caladinho.torre", rodada=encerrada)


@bp.route("/dados")
def dados():
    """O formulário e o resultado da última rolagem.

    Não existe rodada ativa aqui: a rodada nasce resolvida. O que a tela
    precisa é conseguir reler o último resultado depois de um refresh, e é o
    que ``ultima_rodada_dados`` faz — a mesma lição do tabuleiro em branco.
    """
    _exigir_jogo_no_ar("dados")
    rodada = None
    encerrada_id = request.args.get("rodada", type=int)
    if encerrada_id is not None:
        encerrada = db.session.get(RodadaDados, encerrada_id)
        if encerrada is None or encerrada.jogador_id != current_user.id:
            abort(404)
        rodada = encerrada
    elif not request.args.get("nova"):
        rodada = ultima_rodada_dados(current_user)

    vantagem = vantagem_do_jogo("dados")
    fator = fator_de(vantagem)

    sentido = request.args.get("sentido") or (rodada.sentido if rodada else MENOR)
    if sentido not in SENTIDOS:
        sentido = MENOR
    minimo, maximo = limites_do_alvo(sentido, fator)

    alvo = request.args.get("alvo", type=int)
    if alvo is None:
        alvo = rodada.alvo if rodada else 50
    alvo = min(max(alvo, minimo), maximo)

    return render_template(
        "dados.html",
        rodada=visao_da_rodada_dados(rodada),
        sentido=sentido,
        sentidos=SENTIDOS,
        alvo=alvo,
        alvo_min=minimo,
        alvo_max=maximo,
        multiplicador=multiplicador_pagavel_dados(sentido, alvo, fator),
        chance=quantizar_para_baixo(chance_dos_dados(sentido, alvo) * 100),
        vantagem=vantagem,
        tabela=tabela_dos_dados(sentido, fator),
        aposta_max=limite_de_aposta(),
        caixa=_caixa_visivel(),
        historico=historico_dados(current_user),
        hash=_hash_da_aposta(),
    )


@bp.route("/dados/jogar", methods=["POST"])
def dados_jogar():
    _exigir_jogo_no_ar("dados")
    rodada_id = None
    try:
        rodada = jogar_dados(
            current_user,
            (request.form.get("aposta") or "").strip().replace(",", "."),
            request.form.get("sentido"),
            request.form.get("alvo"),
            semente=request.form.get("semente"),
            hash_visto=request.form.get("hash"),
        )
        db.session.commit()
        rodada_id = rodada.id
    except (ErroDeJogo, ErroMonetario) as erro:
        db.session.rollback()
        flash(str(erro), "erro")
    return _depois_do_clique(dados, "caladinho.dados", rodada=rodada_id)


@bp.route("/conferir/<jogo>/<int:numero>")
def conferir_jogo(jogo, numero):
    """O segredo revelado de uma rodada encerrada, e a conta para refazê-la.

    ``numero`` é a rodada da própria pessoa; no crash, é o da rodada de todos.
    Funciona com o jogo fora do ar: prova de rodada passada não depende de o
    dono manter o jogo ligado.
    """
    rodada = rodada_para_conferir(jogo, numero, current_user)
    if rodada is None:
        abort(404)
    return render_template(
        "conferir.html", jogo=jogo, numero=numero, visao=conferir(jogo, rodada)
    )
