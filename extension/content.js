(function() {
    'use strict';

    const BASE_URL = "http://127.0.0.1:5000";
    let vttProcesado = "";
    let pistasCargadas = [];
    let pistaActiva = null;
    let sesionActual = "";

    function limpiarTodo() {
        if (pistaActiva) {
            pistaActiva.pause();
            pistaActiva = null;
        }
        pistasCargadas.forEach(p => URL.revokeObjectURL(p.url));
        pistasCargadas = [];
    }

    async function iniciarDoblajeProgresivo(vttUrl) {
        limpiarTodo();
        console.log("⚡ Solicitando arranque rápido de doblaje IA...");

        try {
            const res = await fetch(`${BASE_URL}/iniciar_doblaje`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ url: vttUrl })
            });

            if (res.ok) {
                const data = await res.json();
                sesionActual = data.sesion_id;
                console.log(`✅ Bloque 1 listo. Descargando ${data.total_bloques} bloques...`);
                cargarBloquesSecuencialmente(data.sesion_id, 0, data.total_bloques);
            }
        } catch (e) {
            console.error("❌ Error conectando con el servidor Python en puerto 5000:", e);
        }
    }

    async function cargarBloquesSecuencialmente(sesionId, idx, total) {
        if (idx >= total || sesionId !== sesionActual) return;

        try {
            const res = await fetch(`${BASE_URL}/bloque/${sesionId}/${idx}`);

            if (res.ok && sesionId === sesionActual) {
                const inicioMs = res.headers.get("X-Inicio-Ms");
                const inicioSeg = inicioMs ? parseInt(inicioMs, 10) / 1000.0 : 0;
                const blob = await res.blob();
                const blobUrl = URL.createObjectURL(blob);
                const audio = new Audio(blobUrl);

                pistasCargadas.push({ inicioSeg, url: blobUrl, audio });

                if (idx === 0) {
                    const video = document.querySelector('video');
                    if (video) video.volume = 0.08;
                    console.log("🎧 ¡Audio doblado en español iniciado!");
                }
                cargarBloquesSecuencialmente(sesionId, idx + 1, total);
            }
        } catch (e) {
            console.error(`❌ Error cargando bloque ${idx}:`, e);
        }
    }

    // Reloj sincronizador con el reproductor cada 150ms
    setInterval(() => {
        const video = document.querySelector('video');
        if (!video || pistasCargadas.length === 0) return;

        if (video.paused) {
            if (pistaActiva && !pistaActiva.paused) pistaActiva.pause();
            return;
        }

        const t = video.currentTime;

        for (let i = 0; i < pistasCargadas.length; i++) {
            const p = pistasCargadas[i];
            const siguienteInicio = (i + 1 < pistasCargadas.length) ? pistasCargadas[i + 1].inicioSeg : 99999;

            if (t >= p.inicioSeg && t < siguienteInicio) {
                if (pistaActiva !== p.audio) {
                    if (pistaActiva) pistaActiva.pause();
                    pistaActiva = p.audio;
                    pistaActiva.currentTime = Math.max(0, t - p.inicioSeg);
                    pistaActiva.playbackRate = video.playbackRate;
                    pistaActiva.play().catch(() => {});
                } else if (pistaActiva.paused && !pistaActiva.ended) {
                    pistaActiva.play().catch(() => {});
                }
                break;
            }
        }
    }, 150);

    // Vigilar la etiqueta <track> de subtítulos en español en el reproductor
    setInterval(() => {
        const tracks = document.querySelectorAll('video track');
        for (let t of tracks) {
            const lang = (t.srclang || '').toLowerCase();
            const label = (t.label || '').toLowerCase();
            if (t.src && (lang.startsWith('es') || label.includes('español') || label.includes('spanish'))) {
                if (t.src !== vttProcesado) {
                    vttProcesado = t.src;
                    iniciarDoblajeProgresivo(t.src);
                }
                break;
            }
        }
    }, 1500);
})();
