"""Limpieza de los precios en bruto que devuelve la API del Ministerio.

Convierte el JSON de la API en una tabla limpia, lista para analizar:
- se queda solo con las columnas útiles y les pone nombres sin tildes ni espacios
- convierte precios y coordenadas de texto ("1,459") a número (1.459)
- normaliza provincias y municipios ("CORUÑA (A)" -> "A Coruña")
- añade la fecha de los datos y descarta valores imposibles
"""
from datetime import datetime

import pandas as pd

# Columna original de la API -> nombre limpio
COLUMNAS = {
    "IDEESS": "id_estacion",
    "Rótulo": "rotulo",
    "Provincia": "provincia",
    "Municipio": "municipio",
    "Localidad": "localidad",
    "Dirección": "direccion",
    "C.P.": "codigo_postal",
    "Latitud": "latitud",
    "Longitud (WGS84)": "longitud",
    "Horario": "horario",
    "Tipo Venta": "tipo_venta",
    "Precio Gasoleo A": "precio_gasoleo_a",
    "Precio Gasoleo Premium": "precio_gasoleo_premium",
    "Precio Gasolina 95 E5": "precio_gasolina_95",
    "Precio Gasolina 98 E5": "precio_gasolina_98",
    "Precio Gases licuados del petróleo": "precio_glp",
}
PRECIOS = [c for c in COLUMNAS.values() if c.startswith("precio_")]

# Precios fuera de este rango (EUR/L) se consideran errores de la fuente
PRECIO_MIN, PRECIO_MAX = 0.5, 4.0


def _a_numero(serie: pd.Series) -> pd.Series:
    """'1,459' -> 1.459 ; '' -> NaN"""
    return pd.to_numeric(
        serie.astype(str).str.strip().str.replace(",", ".", regex=False),
        errors="coerce",
    )


def _articulo_delante(serie: pd.Series) -> pd.Series:
    """'Coruña (A)' -> 'A Coruña' ; 'Grove (O)' -> 'O Grove'"""
    return serie.astype(str).str.strip().str.replace(
        r"^(.*?)\s*\((A|O|As|Os)\)$", r"\2 \1", regex=True
    )


def transformar(data: dict) -> pd.DataFrame:
    df = pd.DataFrame(data["ListaEESSPrecio"])

    # Si la API cambia el nombre de alguna columna, fallar con un mensaje claro
    faltan = set(COLUMNAS) - set(df.columns)
    if faltan:
        raise ValueError(f"La API ha cambiado, faltan columnas: {sorted(faltan)}")

    df = df[list(COLUMNAS)].rename(columns=COLUMNAS)

    # Texto -> número
    for col in ["latitud", "longitud", *PRECIOS]:
        df[col] = _a_numero(df[col])
    df["id_estacion"] = pd.to_numeric(df["id_estacion"]).astype("int64")

    # Precios imposibles -> vacío
    for col in PRECIOS:
        df.loc[(df[col] < PRECIO_MIN) | (df[col] > PRECIO_MAX), col] = float("nan")

    # Textos normalizados
    df["provincia"] = _articulo_delante(df["provincia"]).str.title()
    df["municipio"] = _articulo_delante(df["municipio"])
    for col in ["rotulo", "localidad", "direccion", "codigo_postal", "horario", "tipo_venta"]:
        df[col] = df[col].astype(str).str.strip()

    # Fecha de los datos (la que indica la propia API)
    actualizado = datetime.strptime(data["Fecha"], "%d/%m/%Y %H:%M:%S")
    df["fecha"] = actualizado.date()
    df["fecha_actualizacion"] = actualizado

    # Fuera las gasolineras sin ningún precio de los combustibles que analizamos
    df = df.dropna(subset=PRECIOS, how="all")

    return df.reset_index(drop=True)
