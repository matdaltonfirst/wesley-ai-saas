/* Adds the CSRF token to every same-origin request that changes state, so no
   screen has to remember to. The token comes from <meta name="csrf-token">. */
(function () {
  var meta = document.querySelector('meta[name="csrf-token"]');
  if (!meta || !window.fetch) return;
  var token = meta.content;

  // Plain HTML form posts can't set headers, so add the token as a hidden
  // field just before any same-origin POST form is submitted.
  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!form || form.tagName !== "FORM") return;
    if ((form.method || "get").toLowerCase() !== "post") return;
    if (form.querySelector('input[name="csrf_token"]')) return;
    var action = form.getAttribute("action") || "";
    if (action && action.charAt(0) !== "/" && action.indexOf(location.origin) !== 0) return;
    var input = document.createElement("input");
    input.type = "hidden";
    input.name = "csrf_token";
    input.value = token;
    form.appendChild(input);
  }, true);

  if (!window.fetch) return;
  var original = window.fetch;
  window.fetch = function (input, init) {
    init = init || {};
    var method = (init.method || (input && input.method) || "GET").toUpperCase();
    if (method !== "GET" && method !== "HEAD" && method !== "OPTIONS") {
      var url = typeof input === "string" ? input : (input && input.url) || "";
      var sameOrigin = url.charAt(0) === "/" || url.indexOf(location.origin) === 0;
      if (sameOrigin) {
        var headers = new Headers(init.headers || (input && input.headers) || {});
        if (!headers.has("X-CSRFToken")) headers.set("X-CSRFToken", token);
        init.headers = headers;
      }
    }
    return original.call(this, input, init);
  };
})();
