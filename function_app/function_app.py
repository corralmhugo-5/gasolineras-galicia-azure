import json
import logging
import os
import urllib.request
from datetime import datetime, timezone

import azure.functions as func
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContentSettings

app = func.FunctionApp()

URL = "https://energia.serviciosmin.gob.es/ServiciosRestCarburantes/PreciosCarburantes/EstacionesTerrestres/FiltroCCAA/12"
CONTENEDOR = "raw"


def descargar_precios() -> dict:
    req = urllib.request.Request(URL, headers={
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def guardar_en_datalake(data: dict) -> str:
    hoy = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ruta = f"fecha={hoy}/precios.json"

    cliente = BlobServiceClient(
        account_url=os.environ["DATALAKE_ACCOUNT_URL"],
        credential=DefaultAzureCredential(),
    )
    blob = cliente.get_blob_client(container=CONTENEDOR, blob=ruta)
    blob.upload_blob(
        json.dumps(data, ensure_ascii=False).encode("utf-8"),
        overwrite=True,
        content_settings=ContentSettings(content_type="application/json"),
    )
    return ruta


@app.timer_trigger(schedule="0 0 8 * * *", arg_name="mytimer",
                   run_on_startup=False, use_monitor=False)
def ingest_precios(mytimer: func.TimerRequest) -> None:
    data = descargar_precios()

    n = len(data.get("ListaEESSPrecio", []))
    if n == 0:
        raise ValueError("La API no devolvió ninguna gasolinera")

    ruta = guardar_en_datalake(data)
    logging.info("Guardadas %d gasolineras en %s/%s", n, CONTENEDOR, ruta)