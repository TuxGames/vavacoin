"""Quem pode o quê.

O Banco Central é a autoridade do jogo: emite convite, cria conta e executa o
reset. Não existe outro papel de administrador.

O incômodo disso é conhecido e está registrado no CLAUDE.md: o BC é ao mesmo
tempo uma conta com dinheiro e o poder administrativo, então **quem entrar
nele é dono de tudo**. No começo a resposta era ele não autenticar; o dono
decidiu, de olhos abertos, que o BC entra pelo site e tem god mode. O que
segura isso hoje:

1. **A senha**, com hash, definida só por ``flask senha-bc``. Enquanto ela não
   existe a conta não entra, e trocá-la derruba toda sessão aberta
   (``Usuario.get_id``). Valem para ele os mesmos freios de login de todo
   mundo (:mod:`vavacoin.limite`).
2. **O rastro**: tudo que ele faz fica no ledger ou no diário do god mode.
3. Os poderes são **pedidos explicitamente**, por :func:`exigir_banco_central`.
   Não basta conseguir chamar a função: é preciso passar o BC. Assim o poder
   fica visível na assinatura em vez de implícito em quem tem o import.

Os caminhos são dois: o painel (``rotas/admin.py``, que confere ``eh_admin`` a
cada requisição) e a CLI, que exige acesso ao servidor.
"""

from .erros import SemAutoridade
from .extensoes import db
from .modelos import Usuario


def exigir_banco_central(autoridade, sessao=None):
    """Confere que ``autoridade`` é o Banco Central; devolve a conta dele.

    Recusa ``None`` de propósito, em vez de assumir o BC por conveniência:
    uma operação privilegiada que se autoriza sozinha quando ninguém pediu é
    exatamente o buraco que se quer evitar.
    """
    sessao = sessao or db.session
    if autoridade is None:
        raise SemAutoridade(
            "operação do Banco Central chamada sem autoridade; "
            "passe autoridade=banco_central()"
        )
    if isinstance(autoridade, int):
        autoridade = sessao.get(Usuario, autoridade)
    if not isinstance(autoridade, Usuario):
        raise SemAutoridade(f"autoridade inválida: {autoridade!r}")
    if not autoridade.eh_banco_central:
        raise SemAutoridade(
            f"{autoridade.nome_usuario} não é o Banco Central; "
            "não existe outro papel de administrador"
        )
    return autoridade
