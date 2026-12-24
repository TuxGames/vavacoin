"""Jogo justo: a prova de que o resultado não mudou depois da aposta.

Tudo aqui é função pura, como nos módulos dos jogos. São três entradas:

- o **segredo**, sorteado pelo servidor *antes* da aposta. O que aparece na
  tela é só o SHA-256 dele, e isso amarra o servidor: trocar o segredo depois
  mudaria o hash que a pessoa já viu;
- a **semente**, que é da pessoa e chega junto com a aposta. É a peça que
  fecha o buraco de verdade: sem ela o servidor poderia sortear muitos
  segredos e guardar o que desse o pior tabuleiro;
- o **nonce**, o número da rodada desta pessoa.

O resultado sai das três e de mais nada. Quando a rodada acaba o segredo é
revelado, e qualquer um refaz a conta — a tela entrega o código pronto
(:func:`receita`), para rodar fora do site, porque conferir a casa usando a
própria casa não prova nada.

O crash é o caso à parte: a rodada é uma só para todo mundo e nasce do
relógio, então não há semente de ninguém para entrar. Lá valem o hash antes e
o segredo depois.

**O que isto não prova:** que o pagamento é justo. Isso é a vantagem da casa,
que está à vista em cada jogo.
"""

import hashlib
import hmac
import secrets

#: Tamanho máximo da semente da pessoa. O da coluna.
TAMANHO_DA_SEMENTE = 64


def novo_segredo():
    return secrets.token_hex(32)


def hash_do_segredo(segredo):
    """O que aparece na tela antes da aposta."""
    return hashlib.sha256(segredo.encode("ascii")).hexdigest()


class Sorteio:
    """Os sorteios de uma rodada, na ordem, a partir das três entradas.

    Cada número é ``HMAC-SHA256(segredo, "semente:nonce:i")`` com ``i``
    contando de zero, reduzido por módulo. O viés do módulo sobre 256 bits é
    da ordem de 2⁻²⁵⁰: não existe na prática.

    Imita ``randrange`` e ``sample`` do ``random`` para os jogos não saberem a
    diferença.
    """

    def __init__(self, segredo, semente, nonce):
        self.segredo = segredo
        self.semente = semente
        self.nonce = nonce
        self._i = 0

    def _ate(self, n):
        mensagem = f"{self.semente}:{self.nonce}:{self._i}".encode("utf-8")
        self._i += 1
        digest = hmac.new(self.segredo.encode("ascii"), mensagem, hashlib.sha256)
        return int(digest.hexdigest(), 16) % n

    def randrange(self, inicio, fim=None):
        if fim is None:
            inicio, fim = 0, inicio
        return inicio + self._ate(fim - inicio)

    def sample(self, populacao, quantos):
        restantes = list(populacao)
        return [restantes.pop(self._ate(len(restantes))) for _ in range(quantos)]


# --- a conta para fazer fora do site ----------------------------------------


_SORTEIO = """\
import hashlib, hmac

segredo = {segredo!r}
semente = {semente!r}
nonce = {nonce}
i = -1

def sorteia(n):
    global i
    i += 1
    conta = hmac.new(segredo.encode(), f"{{semente}}:{{nonce}}:{{i}}".encode(), hashlib.sha256)
    return int(conta.hexdigest(), 16) % n

print(hashlib.sha256(segredo.encode()).hexdigest())
"""

_RECEITAS = {
    "mines": _SORTEIO
    + """\
casas = list(range(25))
print(sorted(casas.pop(sorteia(len(casas))) for _ in range({minas})))
""",
    "torre": _SORTEIO + "print([sorteia({portas}) for _ in range({andares})])\n",
    "dados": _SORTEIO + "print(1 + sorteia(100))\n",
    "crash": """\
import hashlib
from decimal import Decimal, ROUND_DOWN

segredo = {segredo!r}
vantagem = Decimal("{vantagem}")

print(hashlib.sha256(segredo.encode()).hexdigest())
u = Decimal((int(segredo, 16) >> 204) + 1) / 2**52
estouro = ((100 - vantagem) / 100 / u).quantize(Decimal("0.01"), ROUND_DOWN)
print(min(max(estouro, Decimal("1.00")), Decimal("25.00")))
""",
}


def receita(jogo, **entradas):
    """O programa que refaz a rodada: imprime o hash e, embaixo, o resultado."""
    return _RECEITAS[jogo].format(**entradas)
