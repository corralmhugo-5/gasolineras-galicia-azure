import json
import sys

import pandas as pd
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient

CUENTA = "https://stgasolinerasgalicia.blob.core.windows.net"
FECHA = sys.argv[1] if len(sys.argv) > 1 else "2026-12-07"

# 1. Leer el JSON del Data Lake
cliente = BlobServiceClient(CUENTA, credential=DefaultAzureCredential())
blob = cliente.get_blob_client("raw", f"fecha={FECHA}/precios.json")
data = json.loads(blob.download_blob().readall())

# 2. Convertirlo en tabla
df = pd.DataFrame(data["ListaEESSPrecio"])

# 3. Limpiar precios: "1,459" -> 1.459  ("" -> vacio)
def a_numero(columna):
    return pd.to_numeric(df[columna].str.replace(",", ".", regex=False), errors="coerce")

df["gasoleo_a"] = a_numero("Precio Gasoleo A")
df["gasolina_95"] = a_numero("Precio Gasolina 95 E5")

info = ["Rótulo", "Municipio", "Provincia", "Dirección"]
pd.set_option("display.width", 200)
pd.set_option("display.max_colwidth", 40)

# 4. Resultados
print(f"\nDatos del {data['Fecha']} - {len(df)} gasolineras en Galicia\n")

print("COLUMNAS QUE TRAE LA API")
print(", ".join(df.columns), "\n")

print("PRECIO MEDIO POR PROVINCIA (EUR/L)")
print(df.groupby("Provincia")[["gasoleo_a", "gasolina_95"]].mean().round(3), "\n")

print("TOP 10 GASOLEO A MAS BARATO")
print(df.nsmallest(10, "gasoleo_a")[info + ["gasoleo_a"]].to_string(index=False), "\n")

print("TOP 10 GASOLEO A MAS CARO")
print(df.nlargest(10, "gasoleo_a")[info + ["gasoleo_a"]].to_string(index=False), "\n")

print("GASOLINERAS EN VILALBA")
vilalba = df[df["Municipio"].str.upper() == "VILALBA"]
print(vilalba[info + ["gasoleo_a", "gasolina_95"]].to_string(index=False))
