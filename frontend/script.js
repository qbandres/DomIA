// util: dormir ms
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

// cola de audio para reproducir en orden (y poder "await")
let audioQueue = Promise.resolve();
function hablarTextoSecuencial(texto) {
  audioQueue = audioQueue.then(() => reproducirTexto(texto));
  return audioQueue; // devolvemos la promesa para poder await
}

async function reproducirTexto(texto) {
  const res = await fetch("http://127.0.0.1:8000/speak", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: texto })
  });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  return new Promise(resolve => {
    audio.onended = resolve;
    audio.play();
  });
}

// selección de elementos por el usuario
document.addEventListener("DOMContentLoaded", () => {
  // Permitir seleccionar/deseleccionar elementos sospechosos
  document.querySelectorAll(".item").forEach(el => {
    el.addEventListener("click", (e) => {
      e.preventDefault(); // bloquea apertura de enlaces/botones reales
      el.classList.toggle("seleccionado");
    });
  });

  // Bloquear todos los <a> para que no abran páginas externas
  document.querySelectorAll("a").forEach(link => {
    link.addEventListener("click", (e) => e.preventDefault());
  });
});

async function enviarRespuestas(contexto) {
  // limpiar feedback previo
  const cont = document.getElementById("feedback");
  cont.innerHTML = "";

  const seleccionados = [...document.querySelectorAll('.seleccionado')]
    .map(el => el.dataset.id);

  const res = await fetch("http://127.0.0.1:8000/evaluate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ context: contexto, selected: seleccionados })
  });

  const data = await res.json();

  if (!data.steps || data.steps.length === 0) {
    // nada faltó: solo resumen
    mostrarMensaje(`<b>${data.summary}</b>`, true);
    await hablarTextoSecuencial(data.summary);
    return;
  }

  await ejecutarSecuencia(data.steps, data.summary);
}

async function ejecutarSecuencia(steps, summary) {
  // por si acaso, limpia resaltado activo previo
  document.querySelectorAll(".highlight-current").forEach(e => e.classList.remove("highlight-current"));

  let prevDelay = 0;
  for (const step of steps) {
    const elemId = step.action.replace("highlight_", "");
    const el = document.querySelector(`[data-id="${elemId}"]`);

    // respetar delay de la IA (0, 2000, 4000, ...)
    const waitMs = Math.max(0, (step.delay || 0) - prevDelay);
    prevDelay = step.delay || prevDelay;
    if (waitMs) await sleep(waitMs);

    if (el) {
      // quitar resaltados previos
      document.querySelectorAll(".highlight-current").forEach(e => e.classList.remove("highlight-current"));
      // aplicar resaltado naranja actual
      el.classList.add("highlight-current");
    }

    // mostrar y leer explicación
    mostrarMensaje(step.text);
    await hablarTextoSecuencial(step.text);

    if (el) {
      // pasar a "revisado": queda en amarillo suave
      el.classList.remove("highlight-current");
      el.classList.add("highlight-done");
    }
  }

  // resumen final
  mostrarMensaje(`<b>${summary}</b>`, true);
  await hablarTextoSecuencial(summary);
}

function mostrarMensaje(texto, final = false) {
  const contenedor = document.getElementById("feedback");
  const p = document.createElement("p");
  p.innerHTML = texto;
  contenedor.appendChild(p);

  if (final) {
    contenedor.style.fontWeight = "bold";
    contenedor.style.color = "#0077cc";
  }
}