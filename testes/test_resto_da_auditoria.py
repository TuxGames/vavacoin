"""Os outros sete pontos da auditoria de dezembro, cada um preso num teste.

4. Cadastro sem freio.                5. Sem comando de backup.
6. Conta de sistema recebia PIX.      7. Trocar a senha não derrubava sessão.
9. Dependências sem versão (e o bcrypt novo recusando senha comprida).

O jogo justo (ponto 8) tem arquivo próprio, ``test_justo.py``. O 10 era só
documentação.
"""

import re
import sqlite3
import stat
from pathlib import Path

import pytest
from conftest import conservacao

from vavacoin.caladinho import criar_casa
from vavacoin.erros import ValorInvalido
from vavacoin.extensoes import db
from vavacoin.limite import LIMITE_DE_CADASTRO, limpar_tudo
from vavacoin.modelos import Usuario, buscar_usuario
from vavacoin.operacoes import criar_convite, encerrar_conta, transferir
from vavacoin.reinos import criar_reino

SENHA = "senha-boa-123"
RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def limite_limpo():
    limpar_tudo()
    yield
    limpar_tudo()


def _entrar(app, nome, senha=SENHA):
    cliente = app.test_client()
    resposta = cliente.post("/entrar", data={"nome_usuario": nome, "senha": senha})
    assert resposta.status_code == 302
    return cliente


def _cadastrar(app, nome, codigo="", ip="10.0.0.1", senha=SENHA):
    return app.test_client().post(
        "/cadastro",
        data={
            "codigo": codigo,
            "nome_usuario": nome,
            "nome_exibicao": nome,
            "senha": senha,
            "confirmacao": senha,
        },
        environ_overrides={"REMOTE_ADDR": ip},
    )


# --- 4. cadastro ------------------------------------------------------------


def test_cadastro_sem_convite_tem_freio_por_endereco(app, bc):
    for n in range(LIMITE_DE_CADASTRO):
        assert _cadastrar(app, f"robo{n}").status_code == 302

    assert _cadastrar(app, "robo-demais").status_code == 429
    assert buscar_usuario("robo-demais") is None
    # Quem está em outro lugar não paga pela rajada.
    assert _cadastrar(app, "gente", ip="10.0.0.2").status_code == 302


def test_convite_valido_passa_pelo_freio_e_convite_inventado_nao(app, bc):
    """A sala inteira entra pelo mesmo wi-fi, cada um com o seu convite."""
    convite = criar_convite(autoridade=bc).codigo
    db.session.commit()
    for n in range(LIMITE_DE_CADASTRO):
        _cadastrar(app, f"chute{n}", codigo="nao-existe")

    assert _cadastrar(app, "chute-demais", codigo="nao-existe").status_code == 429
    assert _cadastrar(app, "convidada", codigo=convite).status_code == 302


# --- 5. backup --------------------------------------------------------------


def _backups(pasta):
    return sorted(pasta.glob("vavacoin-*.sqlite3"))


def test_backup_copia_o_banco_inteiro_e_so_o_dono_le(app, bc, nova_pessoa, tmp_path):
    nova_pessoa(nome="ana", saldo="12.00")
    pasta = tmp_path / "copias"

    resultado = app.test_cli_runner().invoke(args=["backup", "--pasta", str(pasta)])

    assert resultado.exit_code == 0, resultado.output
    (arquivo,) = _backups(pasta)
    assert str(arquivo) in resultado.output
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    with sqlite3.connect(arquivo) as copia:
        saldo = copia.execute(
            "SELECT saldo FROM usuario WHERE nome_normalizado = 'ana'"
        ).fetchone()[0]
    assert saldo == 1200


def test_backup_so_apaga_antigo_quando_pedem_e_so_os_dele(app, bc, tmp_path):
    pasta = tmp_path / "copias"
    pasta.mkdir()
    for dia in ("20260101-000000", "20260102-000000"):
        (pasta / f"vavacoin-{dia}.sqlite3").write_text("velho")
    (pasta / "outra-coisa.sqlite3").write_text("de outro")
    rodar = app.test_cli_runner().invoke

    rodar(args=["backup", "--pasta", str(pasta)])
    assert len(_backups(pasta)) == 3

    rodar(args=["backup", "--pasta", str(pasta), "--manter", "1"])
    (ficou,) = _backups(pasta)
    assert not ficou.name.startswith("vavacoin-2026010")
    assert (pasta / "outra-coisa.sqlite3").exists()


# --- 6. conta de sistema não recebe transferência ---------------------------


@pytest.fixture
def contas_de_sistema(app, bc):
    casa = criar_casa(autoridade=bc)
    cofre = criar_reino("Alfheim", autoridade=bc).cofre
    db.session.commit()
    return {"casa": casa, "cofre": cofre, "bc": bc}


@pytest.mark.parametrize("qual", ["casa", "cofre", "bc"])
def test_conta_de_sistema_nao_recebe_transferencia(
    app, contas_de_sistema, nova_pessoa, qual
):
    ana = nova_pessoa(nome="ana", saldo="20.00")
    destino = contas_de_sistema[qual]
    cliente = _entrar(app, "ana")

    resposta = cliente.post(
        "/transferir", data={"destinatario": destino.nome_usuario, "valor": "5.00"}
    )
    assert resposta.status_code == 404
    with pytest.raises(ValorInvalido):
        transferir(ana, destino, "5.00")
    conservacao()


def test_conta_encerrada_entre_revisar_e_confirmar_nao_recebe(app, bc, nova_pessoa):
    nova_pessoa(nome="ana", saldo="20.00")
    bia = nova_pessoa(nome="bia")
    cliente = _entrar(app, "ana")
    tela = cliente.post(
        "/transferir",
        data={"destinatario": "bia", "valor": "5.00"},
        follow_redirects=True,
    ).get_data(as_text=True)
    token = re.search(r'name="token"[^>]*value="([^"]+)"', tela).group(1)

    encerrar_conta(bia, "saiu da turma", autoridade=bc)
    db.session.commit()
    cliente.post("/transferir/confirmar", data={"token": token})

    db.session.expire_all()
    assert str(buscar_usuario("ana").saldo) == "20.00"
    conservacao()


# --- 7. trocar a senha derruba a sessão -------------------------------------


def test_trocar_a_senha_derruba_quem_estava_dentro(app, bc, nova_pessoa):
    ana = nova_pessoa(nome="ana")
    nova_pessoa(nome="bia")
    invasor, bia = _entrar(app, "ana"), _entrar(app, "bia")
    assert invasor.get("/carteira").status_code == 200

    db.session.get(Usuario, ana.id).definir_senha("outra-senha")
    db.session.commit()

    assert invasor.get("/carteira").status_code == 302
    assert bia.get("/carteira").status_code == 200
    assert _entrar(app, "ana", "outra-senha").get("/carteira").status_code == 200


def test_encerrar_a_conta_derruba_quem_estava_dentro(app, bc, nova_pessoa):
    ana = nova_pessoa(nome="ana")
    cliente = _entrar(app, "ana")
    encerrar_conta(ana, "saiu da turma", autoridade=bc)
    db.session.commit()
    assert cliente.get("/carteira").status_code == 302


@pytest.mark.parametrize("cookie", ["2", "abc", "", "2-", "-2"])
def test_sessao_de_antes_ou_estragada_pede_login_sem_quebrar(
    app, bc, nova_pessoa, cookie
):
    """O cookie de antes desta mudança só tinha o número da conta."""
    nova_pessoa(nome="ana")
    cliente = app.test_client()
    with cliente.session_transaction() as sessao:
        sessao["_user_id"] = cookie
        sessao["_fresh"] = True
    assert cliente.get("/carteira").status_code == 302


# --- 9. versões travadas ----------------------------------------------------


def test_toda_dependencia_tem_versao_exata():
    linhas = (RAIZ / "requirements.txt").read_text(encoding="utf-8").splitlines()
    pacotes = [li for li in linhas if li.strip() and not li.startswith("#")]
    assert pacotes
    assert all(re.fullmatch(r"[A-Za-z0-9-]+==[\d.]+", li) for li in pacotes), pacotes


def test_senha_de_mais_de_72_bytes_nao_quebra(app, bc):
    """O bcrypt 5 passou a recusar o que antes cortava: virava erro 500."""
    comprida = "ã" * 60
    assert _cadastrar(app, "ana", senha=comprida).status_code == 302
    assert _entrar(app, "ana", comprida).get("/carteira").status_code == 200
