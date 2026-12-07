import io
import json
import logging
import os
import urllib.request
from datetime import datetime, timezone

import azure.functions as func
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContentSettings

from transform import transformar

app = func.FunctionApp()

# Silenciar los registros detallados de las librerías de Azure (cada petición HTTP)
logging.getLogger("azure").setLevel(logging.WARNING)

URL = "https://energia.serviciosmin.gob.es/ServiciosRestCarburantes/PreciosCarburantes/EstacionesTerrestres/FiltroCCAA/12"


def descargar_precios() -> dict:
    req = urllib.request.Request(URL, headers={
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def cliente_datalake() -> BlobServiceClient:
    return BlobServiceClient(
        account_url=os.environ["DATALAKE_ACCOUNT_URL"],
        credential=DefaultAzureCredential(),
    )


def subir(cliente: BlobServiceClient, contenedor: str, ruta: str,
          contenido: bytes, tipo: str) -> None:
    cliente.get_blob_client(container=contenedor, blob=ruta).upload_blob(
        contenido,
        overwrite=True,
        content_settings=ContentSettings(content_type=tipo),
    )


@app.timer_trigger(schedule="0 0 8 * * *", arg_name="mytimer",
                   run_on_startup=False, use_monitor=False)
def ingest_precios(mytimer: func.TimerRequest) -> None:
    # 1. Descargar
    data = descargar_precios()
    n = len(data.get("ListaEESSPrecio", []))
    if n == 0:
        raise ValueError("La API no devolvió ninguna gasolinera")

    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    cliente = cliente_datalake()

    # 2. Guardar en bruto (raw)
    subir(cliente, "raw", f"fecha={hoy}/precios.json",
          json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json")
    logging.info("raw: %d gasolineras guardadas", n)

    # 3. Limpiar y guardar en Parquet (processed)
    df = transformar(data)
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False)
    subir(cliente, "processed", f"precios/fecha={hoy}/precios.parquet",
          buffer.getvalue(), "application/vnd.apache.parquet")
    logging.info("processed: %d gasolineras limpias, %d columnas", len(df), df.shape[1])
