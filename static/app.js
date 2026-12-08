(() => {
  const $ = (id) => document.getElementById(id);
  const form = $("form"), archivo = $("archivo"), estado = $("estado"), barra = $("barra");
  const resultado = $("resultado"), texto = $("texto"), enviar = $("enviar");
  const ETIQUETAS = { en_cola: "En cola…", procesando: "Transcribiendo…" };

  function mostrar(msg, esError = false) {
    estado.hidden = false;
    estado.textContent = msg;
    estado.className = esError ? "error" : "";
  }

  archivo.addEventListener("change", () => {
    $("nombre").textContent = archivo.files[0]?.name || "Elegir archivo de audio…";
  });

  async function consultar(id) {
    const r = await fetch(`/api/trabajos/${id}`);
    const d = await r.json();
    if (!r.ok) throw new Error(d.detalle || "Error de red");
    if (d.estado === "completado") {
      barra.hidden = true;
      mostrar("Listo.");
      texto.value = d.texto;
      $("descargar").href = `/api/trabajos/${id}/texto.txt`;
      resultado.hidden = false;
      enviar.disabled = false;
    } else if (d.estado === "error") {
      throw new Error(d.error);
    } else {
      barra.hidden = false;
      barra.value = d.progreso;
      mostrar(`${ETIQUETAS[d.estado]} ${Math.round(d.progreso * 100)} %`);
      setTimeout(() => consultar(id).catch(fallo), 2000);
    }
  }

  function fallo(e) {
    barra.hidden = true;
    enviar.disabled = false;
    mostrar(e.message, true);
  }

  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    resultado.hidden = true;
    enviar.disabled = true;
    const datos = new FormData();
    datos.append("archivo", archivo.files[0]);
    datos.append("idioma", $("idioma").value);
    mostrar("Subiendo archivo…");
    try {
      const r = await fetch("/api/transcribir", { method: "POST", body: datos });
      const d = await r.json();
      if (!r.ok) throw new Error(d.detalle || "No se pudo enviar el archivo.");
      await consultar(d.id);
    } catch (e) { fallo(e); }
  });

  $("copiar").addEventListener("click", async () => {
    await navigator.clipboard.writeText(texto.value);
    mostrar("Texto copiado.");
  });
})();
