/* Formulário que só pode sair uma vez: `<form data-envio-unico>`.
 *
 * Existe por causa do toque duplo em "Confirmar e transferir". No celular, um
 * dedo que treme vira dois envios antes de a página trocar. QUEM GARANTE que
 * isso não vira duas transferências é o servidor (token único no banco); este
 * arquivo só evita o segundo envio sair e a tela piscar com um aviso à toa.
 *
 * Sem JavaScript o formulário continua funcionando, e a garantia continua
 * sendo a do servidor.
 */
(function () {
  "use strict";

  var formularios = document.querySelectorAll("form[data-envio-unico]");
  Array.prototype.forEach.call(formularios, function (formulario) {
    var enviado = false;
    formulario.addEventListener("submit", function (evento) {
      if (enviado) {
        evento.preventDefault();
        return;
      }
      enviado = true;
      var botoes = formulario.querySelectorAll(
        "button[type=submit], input[type=submit]"
      );
      /* Desabilitar depois do envio sair: desabilitar dentro do próprio
         evento tiraria o botão dos dados enviados em alguns navegadores. */
      window.setTimeout(function () {
        Array.prototype.forEach.call(botoes, function (botao) {
          botao.disabled = true;
          botao.setAttribute("aria-busy", "true");
        });
      }, 0);
    });
  });
})();
