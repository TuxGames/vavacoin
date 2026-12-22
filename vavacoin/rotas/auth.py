"""Entrar, sair e a única porta de entrada: o cadastro por convite."""

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from ..erros import ErroMonetario
from ..extensoes import db
from ..formularios import FormularioCadastro, FormularioLogin
from ..limite import limitador_cadastro, limitador_taxa, trava_por_falhas
from ..nomes import normalizar_nome
from ..modelos import (
    CHAVE_CADASTRO_ABERTO,
    Convite,
    buscar_usuario,
    config_ligada,
)

bp = Blueprint("auth", __name__)


def _endereco():
    """De onde veio a tentativa. Chave do limite de taxa.

    Atrás do balanceador do PythonAnywhere, ``remote_addr`` é o balanceador
    — o mesmo endereço para todo mundo —, e usar ele aqui transformava o
    limite de taxa em um limite do site inteiro. Por isso, quando a config
    diz que há um proxy confiável na frente, o endereço vem de ``X-Real-IP``,
    que o balanceador escreve. Fora disso o cabeçalho é ignorado: sem proxy,
    quem chama inventa o valor que quiser.
    """
    if current_app.config.get("CONFIA_X_REAL_IP"):
        real = (request.headers.get("X-Real-IP") or "").strip()
        if real:
            return real
    return request.remote_addr or "desconhecido"


def _convite_livre(codigo):
    """O convite ainda por resgatar com esse código, ou ``None``.

    Só lê. Quem queima o convite é ``cadastrar_por_convite()``, dentro do
    SAVEPOINT dele — o que se decide aqui é apenas se vale preencher o campo.
    Entre esta leitura e o envio do formulário o convite pode ser resgatado
    por outra pessoa, e é o resgate que recusa, como sempre foi.
    """
    return db.session.execute(
        db.select(Convite).where(
            Convite.codigo == codigo, Convite.usuario_id.is_(None)
        )
    ).scalar_one_or_none()


@bp.route("/entrar", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("publico.inicio"))

    formulario = FormularioLogin()
    if formulario.validate_on_submit():
        nome = formulario.nome_usuario.data.strip()

        # Freio 1, do servidor: rajada de um mesmo endereço. Conta toda
        # tentativa, certa ou errada, e é o mais barato de avaliar.
        espera = limitador_taxa.registrar(_endereco())
        if espera:
            flash(f"Tentativas demais. Espere {espera} segundos.", "erro")
            return render_template("login.html", formulario=formulario), 429

        # Freio 2, da conta: erros seguidos nesta conta específica. É este
        # que impede chute paciente — o de cima, sozinho, ainda deixaria
        # milhares de tentativas por dia contra uma senha fraca.
        espera = trava_por_falhas.segundos_de_bloqueio(normalizar_nome(nome))
        if espera:
            flash(
                f"Conta temporariamente bloqueada. Espere {espera} segundos.",
                "erro",
            )
            return render_template("login.html", formulario=formulario), 429

        # Busca pela forma normalizada: quem se cadastrou como "João" entra
        # digitando "joao", que é o que a pessoa faz no celular.
        usuario = buscar_usuario(nome)

        # Conta sem senha (casa, cofre, Banco Central antes do `senha-bc`)
        # nunca bate aqui; a encerrada é o `login_user` abaixo que recusa.
        if usuario is None or not usuario.verificar_senha(formulario.senha.data):
            trava_por_falhas.registrar_falha(normalizar_nome(nome))
            # Mensagem única de propósito: dizer "usuário não existe" entrega
            # quem tem conta para quem está sondando.
            flash("Usuário ou senha incorretos.", "erro")
            return render_template("login.html", formulario=formulario), 401

        if not login_user(usuario):
            trava_por_falhas.registrar_falha(normalizar_nome(nome))
            flash("Esta conta não entra pelo site.", "erro")
            return render_template("login.html", formulario=formulario), 403

        trava_por_falhas.limpar(normalizar_nome(nome))
        return redirect(url_for("publico.inicio"))

    return render_template("login.html", formulario=formulario)


@bp.route("/sair", methods=["POST"])
@login_required
def logout():
    """Só por POST: link de logout é CSRF de brincadeira, mas é CSRF."""
    logout_user()
    flash("Você saiu.", "ok")
    return redirect(url_for("publico.inicio"))


@bp.route("/cadastro", methods=["GET", "POST"])
@bp.route("/cadastro/<codigo>", methods=["GET", "POST"])
def cadastro(codigo=None):
    """Cria a conta. É a única porta de entrada.

    A conta nasce com **saldo zero**, com convite ou sem.

    O convite deixou de ser obrigatório por decisão do dono, e o argumento é
    bom: ele segurava dinheiro numa época em que resgatar valia 50 VVC, e
    essa época acabou. O que segura a porta hoje é o interruptor
    ``cadastro_aberto``, que nasce ligado e vive no painel do Banco Central —
    desligá-lo faz o código voltar a ser exigido, sem deploy.

    O sistema de convite continua inteiro: quem chega com código entra por
    ele, o convite é conferido e queimado, e o link do painel funciona como
    sempre. O que sumiu foi a **obrigação**, não o mecanismo.

    As duas rotas são a mesma tela. ``/cadastro/<codigo>`` é o link que o
    Banco Central manda para a pessoa: ele só **preenche** o campo, que
    continua editável, e o resgate segue sendo o mesmo caminho de sempre. Não
    há atalho de cadastro pelo link — quem chega por ele preenche o resto do
    formulário igual a quem digitou o código na mão.

    Quem manda no POST é sempre o campo do formulário, nunca o caminho: assim
    existe um só lugar de onde o código sai, e trocar o campo depois de abrir
    o link funciona como a pessoa espera.
    """
    if current_user.is_authenticated:
        return redirect(url_for("publico.inicio"))

    aberto = config_ligada(CHAVE_CADASTRO_ABERTO, padrao=True)

    formulario = FormularioCadastro()
    if request.method == "GET" and codigo is not None:
        convite = _convite_livre(codigo)
        if convite is None:
            # Uma linha, no padrão de erro do resto do site. Não diz se o
            # código não existe ou se já foi usado — a diferença não ajuda
            # quem chegou pelo link e ajuda quem está sondando códigos.
            flash("Convite já usado ou inexistente.", "erro")
        else:
            formulario.codigo.data = convite.codigo

    if formulario.validate_on_submit():
        from ..operacoes import cadastrar_por_convite, cadastrar_sem_convite

        # Guarda como a pessoa escreveu; a unicidade é pela forma normalizada.
        nome = formulario.nome_usuario.data.strip()
        digitado = (formulario.codigo.data or "").strip()

        if not digitado and not aberto:
            flash("Precisa de um código de convite.", "erro")
            return render_template(
                "cadastro.html", formulario=formulario, aberto=aberto
            ), 400

        # Sem convite na mão, criar conta é de graça para quem chama e custa
        # um bcrypt para o servidor. Código que não vale conta como tentativa:
        # senão inventar código seria o jeito de não ser contado.
        if not digitado or _convite_livre(digitado) is None:
            espera = limitador_cadastro.registrar(_endereco())
            if espera:
                flash(
                    f"Contas demais criadas daqui. Espere {espera // 60 + 1} "
                    "minutos ou use um convite.",
                    "erro",
                )
                return render_template(
                    "cadastro.html", formulario=formulario, aberto=aberto
                ), 429

        try:
            if digitado:
                # Com código, o caminho é o de sempre: o convite é conferido e
                # queimado. Vale mesmo com o cadastro aberto — quem recebeu um
                # link entrou por ele, e o convite tem de constar como usado.
                usuario = cadastrar_por_convite(
                    nome,
                    formulario.senha.data,
                    digitado,
                    nome_exibicao=formulario.nome_exibicao.data.strip(),
                )
            else:
                usuario = cadastrar_sem_convite(
                    nome,
                    formulario.senha.data,
                    nome_exibicao=formulario.nome_exibicao.data.strip(),
                )
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Esse nome de usuário já existe.", "erro")
            return render_template(
                "cadastro.html", formulario=formulario, aberto=aberto
            ), 409
        except ErroMonetario as erro:
            db.session.rollback()
            current_app.logger.info("cadastro recusado: %s", erro)
            flash(str(erro), "erro")
            return render_template(
                "cadastro.html", formulario=formulario, aberto=aberto
            ), 400

        login_user(usuario)
        flash("Conta criada.", "ok")
        return redirect(url_for("publico.inicio"))

    return render_template("cadastro.html", formulario=formulario, aberto=aberto)
