from flask import Flask, request, send_file, jsonify
from flask_cors import CORS
import edge_tts
import asyncio
import urllib.request
import re
import io
import time
import threading
import uuid

app = Flask(__name__)
CORS(app, expose_headers=["X-Inicio-Ms"])

VOZ = "es-CL-LorenzoNeural"  # Puedes cambiar a "es-MX-JorgeNeural" o "es-MX-DaliaNeural"
SESIONES = {}
MAX_CONCURRENCIA = 4


def tiempo_a_ms(tiempo_str):
    partes = tiempo_str.strip().replace(',', '.').split(':')
    if len(partes) == 3:
        h, m, s = partes
    else:
        h, m, s = 0, partes[0], partes[1]
    return int((int(h) * 3600 + int(m) * 60 + float(s)) * 1000)


def parsear_y_agrupar_vtt(contenido_vtt):
    patron = re.compile(
        r'(\d{1,2}:?\d{2}:\d{2}[.,]\d{3})\s*-->\s*(\d{1,2}:?\d{2}:\d{2}[.,]\d{3})[^\n]*\n(.*?)(?=\r?\n\r?\n|\Z)',
        re.DOTALL
    )
    bloques_crudos = []
    for match in patron.finditer(contenido_vtt):
        inicio = tiempo_a_ms(match.group(1))
        fin = tiempo_a_ms(match.group(2))
        texto = re.sub(r'<[^>]+>', '', match.group(3))
        texto = re.sub(r'\s+', ' ', texto).strip()
        if texto:
            bloques_crudos.append({"inicio": inicio, "fin": fin, "texto": texto})

    bloques = []
    actual = None
    for b in bloques_crudos:
        if not actual:
            actual = dict(b)
        else:
            pausa_entre = b["inicio"] - actual["fin"]
            limite = 120 if len(bloques) == 0 else 240
            if pausa_entre > 1500 or len(actual["texto"]) > limite:
                bloques.append(actual)
                actual = dict(b)
            else:
                actual["fin"] = b["fin"]
                if not actual["texto"].endswith(('.', '?', '!', ',', ';', ':')):
                    actual["texto"] += ","
                actual["texto"] += " " + b["texto"]
    if actual:
        bloques.append(actual)
    return bloques


async def descargar_mp3_crudo(texto, velocidad_pct):
    vel_str = f"+{velocidad_pct}%" if velocidad_pct >= 0 else f"{velocidad_pct}%"
    comunicador = edge_tts.Communicate(texto, VOZ, rate=vel_str)
    datos = bytearray()
    async for chunk in comunicador.stream():
        if chunk["type"] == "audio":
            datos.extend(chunk["data"])
    if not datos:
        raise RuntimeError("edge-tts no devolvió bytes de audio")
    return bytes(datos)


async def generar_bloque_individual(item):
    ventana_seg = max((item["fin"] - item["inicio"]) / 1000.0, 0.8)
    chars_por_seg = len(item["texto"]) / ventana_seg
    vel_estimada = int(((chars_por_seg / 15.5) - 1) * 100)
    vel_final = max(0, min(vel_estimada + 2, 35))
    return await descargar_mp3_crudo(item["texto"], vel_final)


def procesar_resto_en_segundo_plano(sesion_id, bloques):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    semaforo = asyncio.Semaphore(MAX_CONCURRENCIA)

    async def bajar_uno(idx):
        async with semaforo:
            try:
                mp3_bytes = await generar_bloque_individual(bloques[idx])
                SESIONES[sesion_id]["audios"][idx] = {
                    "inicio_ms": bloques[idx]["inicio"],
                    "bytes": mp3_bytes
                }
            except Exception as e:
                print(f"⚠️ Error en bloque {idx} (sesión {sesion_id}): {e}")

    async def bajar_todos():
        tareas = [bajar_uno(idx) for idx in range(1, len(bloques))]
        await asyncio.gather(*tareas)
        SESIONES[sesion_id]["completo"] = True
        print(f"✅ Todos los bloques de la clase listos en segundo plano ({sesion_id}).")

    try:
        loop.run_until_complete(bajar_todos())
    finally:
        loop.close()


@app.route('/iniciar_doblaje', methods=['POST'])
def iniciar_doblaje():
    t0 = time.time()
    data = request.get_json(silent=True) or {}
    vtt_url = data.get('url')
    print(f"📥 Solicitud recibida. URL VTT: {vtt_url}")

    if not vtt_url:
        return jsonify({"error": "No se recibió la URL del subtítulo"}), 400

    try:
        req = urllib.request.Request(
            vtt_url,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Referer': 'https://www.coursera.org/'
            }
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            contenido_vtt = resp.read().decode('utf-8', errors='replace')
    except Exception as e:
        print(f"❌ Error descargando VTT: {e}")
        return jsonify({"error": f"No se pudo descargar el VTT: {e}"}), 502

    bloques = parsear_y_agrupar_vtt(contenido_vtt)
    print(f"📝 Subtítulos parseados: {len(bloques)} bloques")
    if not bloques:
        return jsonify({"error": "El VTT no contiene subtítulos válidos o está vacío"}), 422

    sesion_id = str(uuid.uuid4())[:8]
    SESIONES[sesion_id] = {"total": len(bloques), "audios": {}, "completo": False}

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        mp3_0 = loop.run_until_complete(generar_bloque_individual(bloques[0]))
    except Exception as e:
        loop.close()
        print(f"❌ Error generando bloque 0: {e}")
        return jsonify({"error": f"Error generando audio inicial: {e}"}), 500
    finally:
        if not loop.is_closed():
            loop.close()

    SESIONES[sesion_id]["audios"][0] = {
        "inicio_ms": bloques[0]["inicio"],
        "bytes": mp3_0
    }

    if len(bloques) > 1:
        threading.Thread(
            target=procesar_resto_en_segundo_plano,
            args=(sesion_id, bloques),
            daemon=True
        ).start()
    else:
        SESIONES[sesion_id]["completo"] = True

    print(f"⚡ Primer bloque listo en {time.time() - t0:.2f}s (total: {len(bloques)} bloques)")
    return jsonify({
        "sesion_id": sesion_id,
        "total_bloques": len(bloques),
        "inicio_ms": bloques[0]["inicio"]
    })


@app.route('/bloque/<sesion_id>/<int:idx>', methods=['GET'])
def obtener_bloque(sesion_id, idx):
    sesion = SESIONES.get(sesion_id)
    if not sesion:
        return "No encontrado", 404

    espera = 0
    while idx not in sesion["audios"] and espera < 15:
        time.sleep(0.1)
        espera += 0.1

    if idx not in sesion["audios"]:
        return "Timeout", 504

    info = sesion["audios"][idx]
    buf = io.BytesIO(info["bytes"])
    buf.seek(0)
    resp = send_file(buf, mimetype="audio/mpeg")
    resp.headers["X-Inicio-Ms"] = str(info["inicio_ms"])
    resp.headers["Access-Control-Expose-Headers"] = "X-Inicio-Ms"
    return resp


if __name__ == '__main__':
    print("🚀 Estudio Progresivo (Arranque en 1s) listo en puerto 5000...")
    app.run(port=5000, threaded=True)
