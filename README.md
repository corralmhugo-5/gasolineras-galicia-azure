# ⛽ Gasolineras Galicia — Pipeline de datos en Azure

Pipeline de datos **serverless** en Microsoft Azure que descarga cada día los precios de los combustibles de las **~740 gasolineras de Galicia**, los guarda en un **Data Lake** y los transforma a **Parquet** listo para analizar.

La API pública del Ministerio solo ofrece el precio **del momento**: no guarda histórico. Este proyecto construye ese histórico día a día, para poder analizar la evolución de los precios por zona, marca y combustible.

> Proyecto personal de portfolio · Máster en Big Data Analytics

---

## 🏗️ Arquitectura

```mermaid
flowchart LR
    API["API REST<br/>Precios Carburantes<br/>(Ministerio)"] -->|"cada día<br/>08:00 UTC"| F["Azure Function<br/>ingest_precios<br/>Python 3.12 · Flex Consumption"]
    F -->|"JSON en bruto"| RAW[("ADLS Gen2<br/>contenedor raw")]
    F -->|"transform.py<br/>Parquet limpio"| PROC[("ADLS Gen2<br/>contenedor processed")]
    MI["Identidad administrada<br/>(sin contraseñas)"] -.->|"Storage Blob<br/>Data Contributor"| RAW
    MI -.-> PROC
    F -.->|"registros"| AI["Application Insights"]
```

**Flujo diario:**

1. Un **Timer trigger** ejecuta la Function cada día a las 08:00 UTC (09:00 en España en invierno).
2. Descarga los precios de todas las gasolineras de Galicia desde la API del Ministerio.
3. Guarda el JSON original en `raw/fecha=YYYY-MM-DD/precios.json`.
4. Lo limpia con `transform.py` y guarda el resultado en `processed/precios/fecha=YYYY-MM-DD/precios.parquet`.

El almacenamiento sigue una **arquitectura por capas** (*medallion*): `raw` conserva el dato tal cual llega y `processed` contiene el dato limpio y tipado. Si la limpieza tuviera un error, se puede reprocesar desde `raw` sin perder nada.

---

## 🧰 Tecnologías

| Pieza | Servicio / herramienta |
|---|---|
| Ingesta y transformación | **Azure Functions** (Python 3.12, plan Flex Consumption, modelo de programación v2) |
| Almacenamiento | **Azure Data Lake Storage Gen2** (espacio de nombres jerárquico) |
| Formato analítico | **Parquet** (pandas + pyarrow) |
| Seguridad | **Identidad administrada** asignada por el usuario + RBAC |
| Monitorización | **Application Insights** |
| Desarrollo local | VS Code, Azure Functions Core Tools, **Azurite** (emulador de Storage), Azure CLI |
| Control de versiones | Git + GitHub |

---

## 📁 Estructura del repositorio

```
gasolineras-galicia-azure/
├── function_app/
│   ├── function_app.py      # Function: descarga, guarda en raw y en processed
│   ├── transform.py         # Limpieza de los datos (independiente de Azure)
│   ├── requirements.txt     # Dependencias de Python
│   ├── host.json            # Configuración del runtime de Functions
│   ├── .funcignore          # Lo que NO se despliega a Azure
│   └── .vscode/             # Configuración para depurar con F5
├── scripts/
│   └── explorar_hoy.py      # Análisis exploratorio de un día de datos
└── README.md
```

---

## 🧹 Transformación (`raw` → `processed`)

Problemas detectados en los datos de la API y cómo se resuelven en `transform.py`:

| Problema en el dato original | Solución |
|---|---|
| 40+ columnas, la mayoría vacías (hidrógeno, metanol, amoniaco…) | Se conservan **16 columnas útiles**, renombradas en `snake_case` |
| Precios y coordenadas como texto con coma decimal (`"1,459"`) | Conversión a número (`1.459`) |
| Nombres con artículo al final (`CORUÑA (A)`, `Coruña (A)`) | Normalización a `A Coruña` |
| Precios imposibles por errores de la fuente | Valores fuera de 0,50–4,00 €/L pasan a nulo |
| Gasolineras sin ningún precio de los combustibles analizados | Se descartan |
| Sin fecha en cada registro | Se añaden `fecha` y `fecha_actualizacion` |
| Cambios futuros en la API | Si falta alguna columna esperada, la ejecución falla con un error explícito en vez de guardar datos incorrectos |

Las gasolineras de **venta restringida** (`tipo_venta = R`, p. ej. cooperativas) no se eliminan: se conservan etiquetadas y es la capa de análisis la que decide filtrarlas.

### Esquema de `processed/precios`

| Columna | Tipo | Descripción |
|---|---|---|
| `id_estacion` | int | Identificador único de la gasolinera (permite seguirla en el tiempo) |
| `rotulo` | texto | Marca / nombre comercial |
| `provincia`, `municipio`, `localidad` | texto | Ubicación administrativa |
| `direccion`, `codigo_postal` | texto | Dirección postal |
| `latitud`, `longitud` | float | Coordenadas WGS84 |
| `horario` | texto | Horario de apertura |
| `tipo_venta` | texto | `P` = venta al público · `R` = venta restringida |
| `precio_gasoleo_a` | float | €/L |
| `precio_gasoleo_premium` | float | €/L |
| `precio_gasolina_95` | float | Gasolina 95 E5, €/L |
| `precio_gasolina_98` | float | Gasolina 98 E5, €/L |
| `precio_glp` | float | Autogás (GLP), €/L |
| `fecha` | date | Día de los datos |
| `fecha_actualizacion` | datetime | Fecha y hora indicadas por la API |

**Primer día procesado (7/12/2026):** 740 gasolineras recibidas → 735 válidas · JSON de 847 KB → Parquet de 63 KB (**~13 veces más pequeño**).

---

## 🔐 Seguridad

- **Sin contraseñas ni claves en el código.** La Function se autentica con una **identidad administrada**; en local se usa la sesión de `az login`. Ambas vías se resuelven con `DefaultAzureCredential`.
- **Principio de mínimo privilegio:** la identidad solo tiene el rol *Storage Blob Data Contributor* sobre la cuenta del Data Lake. No puede administrar ni borrar recursos.
- Contenedores **privados** (sin acceso anónimo).
- La configuración local (`local.settings.json`) está excluida de Git y del despliegue.

---

## 💰 Costes

Estimación: **menos de 1 € al mes**.

- Azure Functions en plan **Flex Consumption** con escalado a cero: solo se paga por los segundos de ejecución (~5–15 s al día) con instancias de 512 MB.
- Almacenamiento LRS: menos de 1 GB al año de datos.
- **Alerta de presupuesto** en Cost Management para detectar cualquier gasto inesperado.

---

## 🧠 Decisiones técnicas

- **Flex Consumption** en lugar de Premium o App Service: escala a cero y no hay instancias encendidas permanentemente.
- **Transformación en la misma ejecución** que la ingesta: con un único fichero diario es la opción más simple y fiable. La lógica de limpieza está aislada en `transform.py`, así que puede moverse a una Function independiente activada por Event Grid si el volumen creciera.
- **Parquet** frente a CSV: conserva los tipos de datos, está comprimido y permite lectura por columnas en motores como Synapse o Spark.
- **Particionado por fecha** (`fecha=YYYY-MM-DD`): permite consultar solo los días necesarios.
- **Región Germany West Central:** la suscripción solo permite un conjunto limitado de regiones; se eligió la región europea más consolidada de las disponibles.

---

## 🚀 Ejecutar en local

**Requisitos:** Python 3.12, Azure Functions Core Tools v4, Azure CLI, VS Code con las extensiones *Azure Functions* y *Azurite*.

```powershell
cd function_app
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
az login
```

Crear `function_app/local.settings.json` (no se sube a Git):

```json
{
  "IsEncrypted": false,
  "Values": {
    "AzureWebJobsStorage": "UseDevelopmentStorage=true",
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "DATALAKE_ACCOUNT_URL": "https://<tu-cuenta>.blob.core.windows.net"
  }
}
```

Arrancar Azurite (VS Code → `F1` → *Azurite: Start*) y después:

```powershell
func start
```

Para lanzar la función sin esperar al horario, desde otro terminal:

```powershell
Invoke-RestMethod -Method Post -Uri "http://localhost:7071/admin/functions/ingest_precios" -ContentType "application/json" -Body '{"input":""}'
```

### Despliegue

Desde VS Code: panel de Azure → *Workspace* → *Deploy to Function App*. En la Function App deben existir las variables `DATALAKE_ACCOUNT_URL` y `AZURE_CLIENT_ID` (Client ID de la identidad administrada).

---

## 📊 Primeros resultados (7 de diciembre de 2026)

Análisis exploratorio con `scripts/explorar_hoy.py` sobre un solo día de datos:

| Provincia | Gasóleo A (media) | Gasolina 95 (media) |
|---|---|---|
| A Coruña | 1,705 €/L | 1,457 €/L |
| Pontevedra | 1,708 €/L | 1,464 €/L |
| Ourense | 1,720 €/L | 1,459 €/L |
| Lugo | 1,746 €/L | 1,481 €/L |

- **Lugo** es la provincia con el gasóleo más caro y **A Coruña** la más barata.
- Las 10 gasolineras con el gasóleo más barato están en el **área metropolitana de A Coruña** (Arteixo, Cambre, Culleredo, Bergondo), todas de marcas *low cost*.
- Las más caras se concentran en la **Galicia rural** (Portomarín, Paradela, Navia de Suarna) y en **zonas turísticas** (Sanxenxo).
- Entre la gasolinera más barata (1,459 €) y la más cara (1,919 €) hay **0,46 €/L**: unos 23 € en un depósito de 50 L.

*Datos de un único día; las conclusiones sobre tendencias requieren el histórico que el pipeline va acumulando.*

---

## 🗺️ Próximos pasos

- [x] Data Lake (ADLS Gen2) con capas `raw` y `processed`
- [x] Ingesta diaria automática con Azure Functions
- [x] Transformación a Parquet
- [x] Despliegue en Azure con identidad administrada
- [ ] Capa de resumen diario para visualización
- [ ] Dashboard web (mapa, rankings, comparativas y evolución de precios)
- [ ] Consultas SQL sobre el histórico con Synapse serverless
- [ ] Alertas de bajadas de precio
- [ ] Infraestructura como código (Bicep / Terraform) y CI/CD con GitHub Actions

---

## 📄 Fuente de datos

[Precios de carburantes en las gasolineras españolas](https://datos.gob.es/es/catalogo/e05068001-precio-de-carburantes-en-las-gasolineras-espanolas) — Ministerio para la Transición Ecológica y el Reto Demográfico, publicado en datos.gob.es.

## 👤 Autor

**Hugo Corral Muiño** · [GitHub](https://github.com/corralmhugo-5)
