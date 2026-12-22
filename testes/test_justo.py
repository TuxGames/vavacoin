"""Jogo justo: hash antes, semente da pessoa no meio, segredo depois.

O que está preso aqui é a promessa do ``CLAUDE.md``: quem joga consegue
provar, com uma conta feita fora do site, que o resultado não mudou depois da
aposta — e o segredo não aparece em lugar nenhum enquanto saber dele vale
dinheiro.
"""

import contextlib
import hashlib
import io
import re

import pytest
from conftest import conservacao

from vavacoin import justo
from vavacoin.caladinho import (
    criar_casa,
    criar_rodada,
    criar_rodada_torre,
    hash_da_vez,
    jogar_dados,
    rodada_ativa,
    rodada_compartilhada,
    rodada_torre_ativa,
    ultima_rodada_dados,
)
from vavacoin.dados import MENOR
from vavacoin.erros import ValorInvalido
from vavacoin.extensoes import db
from vavacoin.limite import limpar_tudo
from vavacoin.modelos import RodadaCrash, SegredoDaVez
from vavacoin.operacoes import ajustar_saldo

SENHA = "senha-boa-123"
HASH_NA_TELA = re.compile(r'name="hash" value="([0-9a-f]{64})"')


@pytest.fixture(autouse=True)
def limite_limpo():
    limpar_tudo()
    yield
    limpar_tudo()


@pytest.fixture
def ana(app, bc, nova_pessoa):
    casa = criar_casa(autoridade=bc)
    ajustar_saldo(casa, "2000.00", "caixa", autoridade=bc)
    db.session.commit()
    return nova_pessoa(nome="ana", saldo="100.00")


def _entrar(app, nome="ana"):
    cliente = app.test_client()
    cliente.post("/entrar", data={"nome_usuario": nome, "senha": SENHA})
    return cliente


def _rodar(receita):
    """Roda a conta que a tela entrega e devolve as linhas que ela imprime."""
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        exec(receita, {})  # o texto é nosso: justo.receita
    return saida.getvalue().split("\n")


def _sha(texto):
    return hashlib.sha256(texto.encode()).hexdigest()


# --- a conta, pura ----------------------------------------------------------


def test_o_sorteio_so_depende_das_tres_entradas():
    def tabuleiro(*entradas):
        return justo.Sorteio(*entradas).sample(range(25), 5)

    base = tabuleiro("s", "ana", 1)
    assert base == tabuleiro("s", "ana", 1)
    assert len(set(base)) == 5 and set(base) <= set(range(25))
    assert base != tabuleiro("outro", "ana", 1)
    assert base != tabuleiro("s", "bia", 1)
    assert base != tabuleiro("s", "ana", 2)


def test_o_sorteio_cobre_a_faixa_por_igual():
    vezes = dict.fromkeys(range(1, 101), 0)
    for nonce in range(20_000):
        vezes[justo.Sorteio("segredo", "", nonce).randrange(1, 101)] += 1
    # 200 esperados por face; seis desvios-padrão de folga.
    assert min(vezes.values()) > 115 and max(vezes.values()) < 285


# --- mines, torre e dados ---------------------------------------------------


def test_o_hash_mostrado_antes_e_o_do_segredo_usado(app, ana):
    prometido = hash_da_vez(ana)
    rodada = criar_rodada(ana, "1.00", 3, semente="minha", hash_visto=prometido)
    db.session.commit()

    assert justo.hash_do_segredo(rodada.segredo) == prometido
    assert rodada.semente == "minha"
    assert rodada.casas_com_mina == sorted(
        justo.Sorteio(rodada.segredo, "minha", rodada.nonce).sample(range(25), 3)
    )


def test_cada_rodada_gasta_o_segredo(app, ana):
    primeiro = hash_da_vez(ana)
    um = jogar_dados(ana, "1.00", MENOR, 50, semente="x")
    dois = jogar_dados(ana, "1.00", MENOR, 50, semente="x")
    db.session.commit()
    assert len({primeiro, justo.hash_do_segredo(dois.segredo), hash_da_vez(ana)}) == 3
    assert dois.nonce == um.nonce + 1


def test_aposta_recusada_nao_gasta_o_segredo(app, ana):
    prometido = hash_da_vez(ana)
    db.session.commit()
    with pytest.raises(ValorInvalido):
        criar_rodada(ana, "999999.00", 3)
    db.session.rollback()
    assert hash_da_vez(ana) == prometido


def test_hash_velho_na_tela_recusa_em_vez_de_trocar_calado(app, ana):
    """Duas abas: a segunda mostra um hash que a primeira já gastou."""
    velho = hash_da_vez(ana)
    jogar_dados(ana, "1.00", MENOR, 50, hash_visto=velho)
    db.session.commit()
    antes = ultima_rodada_dados(ana).id

    with pytest.raises(ValorInvalido):
        jogar_dados(ana, "1.00", MENOR, 50, hash_visto=velho)
    db.session.rollback()
    assert ultima_rodada_dados(ana).id == antes
    conservacao()


def test_semente_comprida_demais_e_recusada(app, ana):
    with pytest.raises(ValorInvalido):
        criar_rodada(ana, "1.00", 3, semente="x" * 65)


@pytest.mark.parametrize(
    "tela, comecar, ativa",
    [
        ("mines", {"aposta": "1.00", "minas": "3"}, rodada_ativa),
        ("torre", {"aposta": "1.00", "portas": "3"}, rodada_torre_ativa),
    ],
)
def test_segredo_so_aparece_depois_que_a_rodada_acaba(app, ana, tela, comecar, ativa):
    cliente = _entrar(app)
    formulario = cliente.get(f"/caladinho/{tela}").get_data(as_text=True)
    prometido = HASH_NA_TELA.search(formulario).group(1)
    pendente = db.session.query(SegredoDaVez).one().segredo
    assert pendente not in formulario

    cliente.post(
        f"/caladinho/{tela}/comecar", data={**comecar, "hash": prometido, "semente": "a"}
    )
    rodada = ativa(ana)
    assert rodada.segredo == pendente
    aberta = cliente.get(f"/caladinho/{tela}").get_data(as_text=True)
    assert prometido in aberta and pendente not in aberta
    assert cliente.get(f"/caladinho/conferir/{tela}/{rodada.id}").status_code == 404

    # Encerra perdendo: abre a mina / a armadilha.
    if tela == "mines":
        cliente.post("/caladinho/mines/revelar", data={"casa": rodada.casas_com_mina[0]})
    else:
        cliente.post(
            "/caladinho/torre/abrir", data={"porta": rodada.armadilha_por_andar[0]}
        )
    resultado = cliente.get(f"/caladinho/{tela}").get_data(as_text=True)
    assert f"/caladinho/conferir/{tela}/{rodada.id}" in resultado
    conferencia = cliente.get(f"/caladinho/conferir/{tela}/{rodada.id}")
    corpo = conferencia.get_data(as_text=True)
    assert conferencia.status_code == 200
    assert pendente in corpo and prometido in corpo and "Confere" in corpo


def test_a_conta_da_tela_da_o_mesmo_resultado_fora_do_site(app, ana):
    from vavacoin.caladinho import conferir

    # Aspas e barra: a semente é da pessoa e vai parar dentro do código.
    semente = "o'aspas\"\\ é <b>"
    mines = criar_rodada(ana, "1.00", 5, semente=semente)
    torre = criar_rodada_torre(ana, "1.00", 4, semente=semente)
    dados = jogar_dados(ana, "1.00", MENOR, 50, semente=semente)
    mines.estado, torre.estado = "estourada", "estourada"
    db.session.commit()

    for jogo, rodada, resultado in (
        ("mines", mines, mines.casas_com_mina),
        ("torre", torre, torre.armadilha_por_andar),
        ("dados", dados, dados.resultado),
    ):
        visao = conferir(jogo, rodada)
        assert visao["confere"]
        linhas = _rodar(visao["receita"])
        assert linhas[0] == _sha(rodada.segredo) == visao["hash"]
        assert linhas[1] == str(resultado)


def test_resultado_trocado_no_banco_e_denunciado(app, ana):
    rodada = jogar_dados(ana, "1.00", MENOR, 50, semente="a")
    rodada.resultado = rodada.resultado % 100 + 1
    db.session.commit()
    corpo = _entrar(app).get(f"/caladinho/conferir/dados/{rodada.id}")
    assert "Não confere" in corpo.get_data(as_text=True)


def test_ninguem_confere_a_rodada_dos_outros_nem_a_antiga(app, ana, nova_pessoa):
    nova_pessoa(nome="bia")
    rodada = jogar_dados(ana, "1.00", MENOR, 50)
    antiga = jogar_dados(ana, "1.00", MENOR, 50)
    antiga.segredo = antiga.semente = antiga.nonce = None
    db.session.commit()

    assert _entrar(app, "bia").get(
        f"/caladinho/conferir/dados/{rodada.id}"
    ).status_code == 404
    cliente = _entrar(app)
    assert cliente.get(f"/caladinho/conferir/dados/{rodada.id}").status_code == 200
    # Rodada de antes do jogo justo não tem segredo guardado.
    assert cliente.get(f"/caladinho/conferir/dados/{antiga.id}").status_code == 404
    assert cliente.get("/caladinho/conferir/roleta/1").status_code == 404


# --- crash ------------------------------------------------------------------


def test_crash_mostra_o_hash_na_janela_e_o_segredo_so_depois_do_voo(app, ana, relogio):
    cliente = _entrar(app)
    relogio.na_janela()
    numero = relogio.numero
    ciclo = cliente.get("/caladinho/crash/ciclo").get_json()
    segredo = rodada_compartilhada(numero).segredo

    assert ciclo["hash"] == _sha(segredo)
    assert segredo not in str(ciclo)
    tela = cliente.get("/caladinho/crash").get_data(as_text=True)
    assert ciclo["hash"] in tela and segredo not in tela
    conferir = f"/caladinho/conferir/crash/{numero}"
    assert cliente.get(conferir).status_code == 404
    assert cliente.get(f"/caladinho/conferir/crash/{numero + 1}").status_code == 404

    relogio.depois_do_voo()
    corpo = cliente.get(conferir).get_data(as_text=True)
    assert segredo in corpo and "Confere" in corpo


def test_crash_conta_da_tela_da_o_estouro(app, ana):
    from vavacoin.caladinho import conferir

    for numero in range(40):
        rodada = rodada_compartilhada(numero)
        visao = conferir("crash", rodada)
        assert visao["confere"]
        assert _rodar(visao["receita"])[:2] == [
            _sha(rodada.segredo),
            str(rodada.ponto_de_estouro),
        ]


def test_crash_historico_leva_para_a_conferencia(app, ana, relogio):
    cliente = _entrar(app)
    relogio.na_janela()
    numero = relogio.numero
    cliente.post("/caladinho/crash/apostar", data={"aposta": "1.00", "alvo": "2.00"})
    assert db.session.query(RodadaCrash).count() == 1
    relogio.depois_do_voo()
    tela = cliente.get("/caladinho/crash").get_data(as_text=True)
    assert f"/caladinho/conferir/crash/{numero}" in tela
