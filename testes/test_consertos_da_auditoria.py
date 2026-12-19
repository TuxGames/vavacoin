"""Os três problemas do topo da auditoria de dezembro, cada um preso num teste.

1. **Painel desfazia saldo.** Salvar uma linha (ou trocar senha na aba de
   senhas) mandava o saldo de quando a tela abriu, e o servidor ajustava se
   ele fosse diferente do de agora — desfazendo o que entrou no meio.
2. **Freio de login travava o site.** No PythonAnywhere ``remote_addr`` é o
   balanceador; o limite por endereço virava um limite da turma inteira.
3. **Transferência dupla.** Dois toques em Confirmar saíam com o mesmo
   cookie, e cada um achava a pendência na sessão.
"""

import re
from decimal import Decimal

import pytest
from conftest import conservacao

from vavacoin.extensoes import db
from vavacoin.limite import LIMITE_DE_TAXA, limpar_tudo
from vavacoin.modelos import Transacao, TransferenciaConfirmada, Usuario
from vavacoin.moeda import mover

SENHA_BC = "senha-do-banco-central-123"
SENHA = "senha-boa-123"


@pytest.fixture(autouse=True)
def limite_limpo():
    limpar_tudo()
    yield
    limpar_tudo()


def _entrar(cliente, usuario, senha, **extra):
    return cliente.post(
        "/entrar",
        data={"nome_usuario": usuario, "senha": senha},
        follow_redirects=False,
        **extra,
    )


@pytest.fixture
def painel(app, bc):
    bc.definir_senha(SENHA_BC)
    db.session.commit()
    cliente = app.test_client()
    _entrar(cliente, "banco_central", SENHA_BC)
    return cliente


@pytest.fixture
def ana(nova_pessoa):
    return nova_pessoa(nome="ana", com_convite=True, saldo="50.00")


@pytest.fixture
def bia(nova_pessoa):
    return nova_pessoa(nome="bia", com_convite=True, saldo="10.00")


def _saldo(conta):
    db.session.expire_all()
    return db.session.get(Usuario, conta.id).saldo


def _ganho_no_meio(bc, conta, valor="30.00"):
    """Dinheiro que entra entre abrir a tela e clicar em Salvar."""
    mover(bc, conta, Decimal(valor), motivo="ganhou no meio")
    db.session.commit()


# --- 1. painel não desfaz saldo --------------------------------------------


def test_salvar_a_linha_sem_mexer_no_saldo_nao_desfaz_ganho(app, bc, painel, ana):
    """O bug: renomear com a tela aberta apagava o que a conta ganhou."""
    mostrado = str(ana.saldo)  # 50.00, o que a tela desenhou
    _ganho_no_meio(bc, ana)  # agora 80.00

    resposta = painel.post(
        f"/painel/conta/{ana.id}",
        data={
            "nome_usuario": "Ana",
            "senha": "",
            "motivo": "",
            "saldo": mostrado,
            "saldo_original": mostrado,
        },
        follow_redirects=True,
    )

    assert resposta.status_code == 200
    assert _saldo(ana) == Decimal("80.00")
    assert db.session.get(Usuario, ana.id).nome_usuario == "Ana"
    conservacao()


def test_ajuste_sobre_saldo_que_mudou_e_recusado(app, bc, painel, ana):
    """Mudou o número com a tela velha: recusa, e diz o saldo de agora."""
    _ganho_no_meio(bc, ana)
    linhas_antes = db.session.query(Transacao).count()

    resposta = painel.post(
        f"/painel/conta/{ana.id}",
        data={"saldo": "20.00", "saldo_original": "50.00", "motivo": "corrigir"},
        follow_redirects=True,
    )

    assert resposta.status_code == 400
    assert "mudou de 50.00 para 80.00" in resposta.get_data(as_text=True)
    assert _saldo(ana) == Decimal("80.00")
    assert db.session.query(Transacao).count() == linhas_antes
    conservacao()


def test_ajuste_com_a_tela_em_dia_continua_valendo(app, bc, painel, ana):
    resposta = painel.post(
        f"/painel/conta/{ana.id}",
        data={"saldo": "20.00", "saldo_original": "50.00", "motivo": "corrigir"},
        follow_redirects=True,
    )
    assert resposta.status_code == 200
    assert _saldo(ana) == Decimal("20.00")
    conservacao()


def test_formulario_antigo_sem_saldo_mostrado_nao_ajusta(app, bc, painel, ana):
    """Tela aberta antes desta correção: com número diferente, não decide."""
    _ganho_no_meio(bc, ana)
    resposta = painel.post(
        f"/painel/conta/{ana.id}",
        data={"saldo": "50.00"},
        follow_redirects=True,
    )
    assert resposta.status_code == 400
    assert "recarregue" in resposta.get_data(as_text=True)
    assert _saldo(ana) == Decimal("80.00")


def test_a_linha_do_painel_manda_o_saldo_mostrado(app, bc, painel, ana):
    corpo = painel.get("/painel/").get_data(as_text=True)
    assert re.search(
        rf'form="linha-{ana.id}"\s+name="saldo_original" value="50.00"', corpo
    )


def test_aba_de_senhas_troca_senha_sem_desfazer_ganho(app, bc, painel, ana):
    """A aba de senhas mandava o saldo escondido; agora não manda nada."""
    corpo = painel.get("/painel/senhas").get_data(as_text=True)
    assert 'name="saldo"' not in corpo

    _ganho_no_meio(bc, ana)
    painel.post(
        f"/painel/conta/{ana.id}",
        data={"senha": "outra-senha-boa"},
        follow_redirects=True,
    )

    assert _saldo(ana) == Decimal("80.00")
    assert db.session.get(Usuario, ana.id).verificar_senha("outra-senha-boa")
    conservacao()


# --- 2. freio de login por pessoa, não pelo balanceador ----------------------


def _rajada_de_erros(app, endereco_real, quantas):
    cliente = app.test_client()
    for _ in range(quantas):
        _entrar(
            cliente,
            "ninguem",
            "errada",
            environ_base={"REMOTE_ADDR": "10.0.0.1"},
            headers={"X-Real-IP": endereco_real},
        )


def test_atras_do_proxy_rajada_de_um_nao_tranca_os_outros(app, bc, ana):
    """O bug: no PythonAnywhere todo mundo chega com o IP do balanceador."""
    app.config["CONFIA_X_REAL_IP"] = True
    _rajada_de_erros(app, "200.1.1.1", LIMITE_DE_TAXA + 3)

    resposta = _entrar(
        app.test_client(),
        "ana",
        SENHA,
        environ_base={"REMOTE_ADDR": "10.0.0.1"},
        headers={"X-Real-IP": "200.2.2.2"},
    )
    assert resposta.status_code == 302  # entrou


def test_atras_do_proxy_quem_faz_rajada_continua_freado(app, bc, ana):
    app.config["CONFIA_X_REAL_IP"] = True
    _rajada_de_erros(app, "200.1.1.1", LIMITE_DE_TAXA)

    resposta = _entrar(
        app.test_client(),
        "ana",
        SENHA,
        environ_base={"REMOTE_ADDR": "10.0.0.1"},
        headers={"X-Real-IP": "200.1.1.1"},
    )
    assert resposta.status_code == 429


def test_sem_proxy_o_cabecalho_e_ignorado(app, bc, ana):
    """Sem balanceador na frente, quem chama escreve o cabeçalho que quiser."""
    app.config["CONFIA_X_REAL_IP"] = False
    cliente = app.test_client()
    for i in range(LIMITE_DE_TAXA):
        _entrar(
            cliente,
            "ninguem",
            "errada",
            environ_base={"REMOTE_ADDR": "200.9.9.9"},
            headers={"X-Real-IP": f"1.1.1.{i}"},
        )
    resposta = _entrar(
        cliente,
        "ana",
        SENHA,
        environ_base={"REMOTE_ADDR": "200.9.9.9"},
        headers={"X-Real-IP": "1.1.1.250"},
    )
    assert resposta.status_code == 429


def test_producao_confia_no_balanceador():
    from vavacoin.config import Config, ConfigProducao, ConfigTeste

    assert ConfigProducao.CONFIA_X_REAL_IP is True
    assert ConfigTeste.CONFIA_X_REAL_IP is False
    assert Config.CONFIA_X_REAL_IP in (True, False)


# --- 3. transferência uma vez por confirmação --------------------------------


def _token(corpo):
    achado = re.search(r'name="token"[^>]*value="([^"]+)"', corpo)
    assert achado, "token de confirmação não apareceu na página"
    return achado.group(1)


def _cookie_de_sessao(cliente):
    cookie = cliente.get_cookie("session")
    return cookie.value if cookie is not None else None


def test_toque_duplo_em_confirmar_transfere_uma_vez(app, bc, ana, bia):
    """O bug: o segundo envio sai com o mesmo cookie e acha a pendência."""
    cliente = app.test_client()
    _entrar(cliente, "ana", SENHA)
    corpo = cliente.post(
        "/transferir",
        data={"destinatario": "bia", "valor": "5.00", "motivo": ""},
        follow_redirects=True,
    ).get_data(as_text=True)
    token = _token(corpo)
    cookie_com_pendencia = _cookie_de_sessao(cliente)

    primeira = cliente.post("/transferir/confirmar", data={"token": token})
    assert primeira.status_code == 302

    # O segundo toque saiu antes da resposta do primeiro: mesmo cookie.
    cliente.set_cookie("session", cookie_com_pendencia)
    segunda = cliente.post(
        "/transferir/confirmar", data={"token": token}, follow_redirects=True
    )

    assert segunda.status_code == 200
    assert "já foi feita" in segunda.get_data(as_text=True)
    assert _saldo(ana) == Decimal("45.00")
    assert _saldo(bia) == Decimal("15.00")
    assert db.session.query(TransferenciaConfirmada).count() == 1
    conservacao()


def test_transferencia_registra_o_token_com_a_transacao(app, bc, ana, bia):
    from vavacoin.operacoes import transferir_uma_vez

    transacao = transferir_uma_vez(ana.id, bia.id, Decimal("1.00"), "tok-1")
    db.session.commit()

    registro = db.session.query(TransferenciaConfirmada).one()
    assert registro.token == "tok-1"
    assert registro.usuario_id == ana.id
    assert registro.transacao_id == transacao.id


def test_mesmo_token_no_nucleo_nao_move_de_novo(app, bc, ana, bia):
    from vavacoin.erros import TransferenciaJaFeita
    from vavacoin.operacoes import transferir_uma_vez

    transferir_uma_vez(ana.id, bia.id, Decimal("2.00"), "tok-2")
    db.session.commit()
    with pytest.raises(TransferenciaJaFeita):
        transferir_uma_vez(ana.id, bia.id, Decimal("2.00"), "tok-2")
    db.session.rollback()

    assert _saldo(ana) == Decimal("48.00")
    conservacao()


def test_falha_de_saldo_nao_queima_o_token(app, bc, ana, bia):
    """Se o movimento falha, o token sai junto: nada fica meio gravado."""
    from vavacoin.erros import SaldoInsuficiente
    from vavacoin.operacoes import transferir_uma_vez

    with pytest.raises(SaldoInsuficiente):
        transferir_uma_vez(ana.id, bia.id, Decimal("999.00"), "tok-3")
    db.session.rollback()
    assert db.session.query(TransferenciaConfirmada).count() == 0


def test_tela_de_confirmacao_trava_o_botao(app, bc, ana, bia):
    cliente = app.test_client()
    _entrar(cliente, "ana", SENHA)
    corpo = cliente.post(
        "/transferir",
        data={"destinatario": "bia", "valor": "5.00", "motivo": ""},
        follow_redirects=True,
    ).get_data(as_text=True)
    assert "data-envio-unico" in corpo
    assert "envio-unico.js" in corpo
